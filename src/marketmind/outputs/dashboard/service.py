"""
Integrated Dashboard View Service (Architecture Section 8.1)
Consolidates Market status, News & SEC filings, Quants/Tech findings,
Hypothesis-testing status, Devil's Advocate & Risk Panel conclusions,
Synthesized insights, Alerts, Live Trades Staging, and Provider Health.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.models.architecture import (
    DecisionMemo,
    RiskPanelReview,
    StagedTrade,
    SynthesisRecordModel,
)
from marketmind.models.risk import Alert
from marketmind.schemas.contracts import IntegratedDashboardContract
from marketmind.services.market_data import market_data_registry
from marketmind.services.risk import risk_engine


class IntegratedDashboardService:
    """Builds the consolidated Integrated Dashboard View payload."""

    DEFAULT_WATCHLIST = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK", "SBIN"]

    async def get_dashboard_view(
        self,
        session: AsyncSession,
        symbol: Optional[str] = None,
    ) -> IntegratedDashboardContract:
        now = datetime.now(timezone.utc)
        indices = await market_data_registry.get_indices()
        provider_statuses = await market_data_registry.get_provider_statuses()

        monitored: List[Dict[str, Any]] = []
        target_symbols = [symbol.upper()] if symbol else self.DEFAULT_WATCHLIST
        for sym in target_symbols[:6]:
            q = await market_data_registry.get_quote(sym)
            monitored.append(
                {
                    "symbol": q.symbol,
                    "exchange": q.exchange,
                    "last_price": q.last_price,
                    "change_pct": q.change_pct,
                    "volume": q.volume,
                    "data_status": q.data_status.value,
                    "quote_timestamp": q.quote_timestamp.isoformat(),
                }
            )

        syn_stmt = select(SynthesisRecordModel).order_by(SynthesisRecordModel.as_of.desc())
        if symbol:
            syn_stmt = syn_stmt.where(SynthesisRecordModel.instrument == symbol.upper())
        latest_syn = (await session.execute(syn_stmt.limit(1))).scalars().first()

        panel_stmt = select(RiskPanelReview).order_by(RiskPanelReview.created_at.desc())
        if symbol:
            panel_stmt = panel_stmt.where(RiskPanelReview.instrument == symbol.upper())
        latest_panel = (await session.execute(panel_stmt.limit(1))).scalars().first()

        memo_stmt = select(DecisionMemo).order_by(DecisionMemo.created_at.desc())
        if symbol:
            memo_stmt = memo_stmt.where(DecisionMemo.instrument == symbol.upper())
        latest_memo = (await session.execute(memo_stmt.limit(1))).scalars().first()

        alert_stmt = select(Alert).where(Alert.is_dismissed == False).order_by(Alert.created_at.desc()).limit(10)
        if symbol:
            alert_stmt = alert_stmt.where(Alert.symbol == symbol.upper())
        alerts = (await session.execute(alert_stmt)).scalars().all()

        stage_stmt = select(StagedTrade).order_by(StagedTrade.created_at.desc()).limit(10)
        if symbol:
            stage_stmt = stage_stmt.where(StagedTrade.instrument == symbol.upper())
        staged_rows = (await session.execute(stage_stmt)).scalars().all()

        return IntegratedDashboardContract(
            as_of=now,
            operating_mode=settings.DEFAULT_TRADING_MODE.value,
            kill_switch_active=risk_engine.is_kill_switch_active,
            market_status={
                "indices": [i.model_dump(mode="json") for i in indices],
                "monitored_count": len(monitored),
            },
            monitored_instruments=monitored,
            news_and_filings=latest_syn.news_and_filings if latest_syn else [],
            quants_tech_findings=latest_syn.quantitative_analysis if latest_syn else None,
            hypothesis_testing=(
                {"runs": latest_syn.hypotheses_and_simulations} if latest_syn else None
            ),
            risk_panel_conclusions=(
                {
                    "review_id": latest_panel.id,
                    "instrument": latest_panel.instrument,
                    "risk_status": latest_panel.risk_status,
                    "main_thesis": latest_panel.main_thesis,
                    "strongest_counter_thesis": latest_panel.strongest_counter_thesis,
                    "key_risks": latest_panel.key_risks,
                    "opposing_viewpoints": latest_panel.opposing_viewpoints,
                    "human_review_required": latest_panel.human_review_required,
                }
                if latest_panel
                else None
            ),
            synthesized_insights=latest_syn.insights if latest_syn else [],
            latest_decision_memo=(
                {
                    "memo_id": latest_memo.id,
                    "trace_id": latest_memo.trace_id,
                    "instrument": latest_memo.instrument,
                    "status": latest_memo.status,
                    "human_approval_status": latest_memo.human_approval_status,
                    "changes_since_previous_memo": latest_memo.changes_since_previous_memo,
                    "created_at": latest_memo.created_at.isoformat(),
                }
                if latest_memo
                else None
            ),
            current_alerts=[
                {
                    "alert_id": a.id,
                    "symbol": a.symbol,
                    "alert_type": a.alert_type,
                    "severity": a.severity,
                    "title": a.title,
                    "message": a.message,
                    "memo_id": a.memo_id,
                    "evidence_ids": a.evidence_ids,
                }
                for a in alerts
            ],
            live_trades_staging=[
                {
                    "staged_trade_id": s.id,
                    "instrument": s.instrument,
                    "exchange": s.exchange,
                    "side": s.side,
                    "quantity": s.quantity,
                    "proposed_price": float(s.proposed_price),
                    "stop_loss": float(s.stop_loss),
                    "targets": s.targets,
                    "approval_status": s.approval_status,
                    "data_freshness": s.data_freshness,
                    "expires_at": s.expires_at.isoformat(),
                }
                for s in staged_rows
            ],
            data_freshness_and_provider_health={
                "providers": provider_statuses,
                "sec_edgar_enabled": settings.SEC_EDGAR_ENABLED,
                "social_signals_trust_policy": "untrusted_signal",
                "latest_synthesis_data_quality": latest_syn.data_quality if latest_syn else "none",
            },
        )


integrated_dashboard_service = IntegratedDashboardService()
