"""
Event-Driven Alerts & Notifications Service (Architecture Section 8.4)
Deduplicates, severity-ranks, and links alerts directly to Evidence IDs,
Synthesis ID, and Final Decision Memo ID.
"""

from datetime import datetime, timedelta, timezone
import hashlib
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.events import event_bus
from marketmind.models.risk import Alert
from marketmind.schemas.contracts import (
    DataQualityStatus,
    DecisionMemoContract,
    DecisionMemoStatus,
    StagedTradeContract,
    SynthesisContract,
)


class AlertsNotificationService:
    """Emits deduplicated, evidence-linked alerts across DB and WebSockets."""

    SEVERITY_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}

    async def emit_pipeline_alerts(
        self,
        session: AsyncSession,
        synthesis: SynthesisContract,
        memo: DecisionMemoContract,
        staged_trade: Optional[StagedTradeContract] = None,
    ) -> List[Dict[str, Any]]:
        candidates: List[Dict[str, Any]] = []

        # 1. Data outage / stale feed alert
        if synthesis.data_quality in {DataQualityStatus.STALE, DataQualityStatus.UNAVAILABLE}:
            candidates.append(
                {
                    "alert_type": "DATA_QUALITY_WARNING",
                    "severity": "HIGH",
                    "title": f"{synthesis.instrument}: Market data {synthesis.data_quality.value.upper()}",
                    "message": "; ".join(synthesis.data_quality_warnings[:2]) or "Market feed stale or unavailable.",
                }
            )

        # 2. Hypothesis test completion alert
        if synthesis.hypotheses_and_simulations:
            last_h = synthesis.hypotheses_and_simulations[-1].get("hypothesis", {})
            candidates.append(
                {
                    "alert_type": "HYPOTHESIS_TEST_COMPLETED",
                    "severity": "MEDIUM" if last_h.get("status") == "supported" else "LOW",
                    "title": f"{synthesis.instrument}: Hypothesis test concluded '{last_h.get('status')}'",
                    "message": str(last_h.get("statement", "")),
                }
            )

        # 3. Risk threshold breach / thesis rejection
        if memo.status == DecisionMemoStatus.REJECTED_BY_RISK:
            candidates.append(
                {
                    "alert_type": "RISK_THRESHOLD_BREACH",
                    "severity": "HIGH",
                    "title": f"{synthesis.instrument}: Proposal rejected by Devil's Advocate & Risk Panel",
                    "message": "; ".join(synthesis.risk_panel.get("key_risks", [])[:2]),
                }
            )

        # 4. Staged trade awaiting human approval
        if staged_trade is not None:
            candidates.append(
                {
                    "alert_type": "STAGED_TRADE_AWAITING_APPROVAL",
                    "severity": "HIGH",
                    "title": f"{synthesis.instrument}: {staged_trade.side} {staged_trade.quantity} staged for human review",
                    "message": (
                        f"Proposed {staged_trade.side} @ {staged_trade.proposed_price} "
                        f"(SL {staged_trade.stop_loss}, Targets {staged_trade.targets}) expires at {staged_trade.expires_at.isoformat()}."
                    ),
                }
            )

        # Sort by severity descending and deduplicate within 10-minute cooldown
        candidates.sort(key=lambda c: self.SEVERITY_RANK.get(c["severity"], 1), reverse=True)
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=10)
        persisted_alerts: List[Dict[str, Any]] = []

        for item in candidates:
            dedup_raw = f"{synthesis.instrument}:{item['alert_type']}:{item['title']}"
            dedup_hash = hashlib.sha256(dedup_raw.encode("utf-8")).hexdigest()

            stmt = select(Alert).where(Alert.dedup_hash == dedup_hash, Alert.created_at >= cutoff)
            existing = (await session.execute(stmt)).scalars().first()
            if existing:
                continue

            row = Alert(
                symbol=synthesis.instrument,
                alert_type=item["alert_type"],
                severity=item["severity"],
                title=item["title"],
                message=item["message"],
                dedup_hash=dedup_hash,
                memo_id=memo.memo_id,
                synthesis_id=synthesis.synthesis_id,
                evidence_ids=synthesis.evidence_ids[:8],
                trigger_data={"status": memo.status.value, "timeframe": synthesis.timeframe},
            )
            session.add(row)
            await session.flush()

            payload = {
                "alert_id": row.id,
                "symbol": row.symbol,
                "alert_type": row.alert_type,
                "severity": row.severity,
                "title": row.title,
                "message": row.message,
                "memo_id": row.memo_id,
                "synthesis_id": row.synthesis_id,
                "evidence_ids": row.evidence_ids,
                "created_at": row.created_at.isoformat() if row.created_at else datetime.now(timezone.utc).isoformat(),
            }
            persisted_alerts.append(payload)
            await event_bus.publish("alerts", {"type": "ALERT", "alert": payload})

        return persisted_alerts


alerts_notification_service = AlertsNotificationService()
