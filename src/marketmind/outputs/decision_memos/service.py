"""
Final Decision Memo Service (Architecture Section 8.3)
Generates persistent, human-readable Decision Memos linked to Synthesis,
Staged Trades, Risk Panel challenges, and computes deltas since the previous memo.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.models.architecture import DecisionMemo
from marketmind.schemas.contracts import (
    DecisionMemoContract,
    DecisionMemoStatus,
    RiskPanelContract,
    StagedTradeContract,
    SynthesisContract,
)


class DecisionMemoService:
    """Creates auditable, persistent Final Decision Memos."""

    async def create_memo(
        self,
        session: AsyncSession,
        run_id: str,
        trace_id: str,
        synthesis: SynthesisContract,
        status: DecisionMemoStatus,
        risk_panel: RiskPanelContract,
        staged_trade: Optional[StagedTradeContract] = None,
    ) -> DecisionMemoContract:
        memo_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        exchange = str(synthesis.current_situation.get("exchange", "NSE"))

        # Fetch previous memo for delta tracking ("What changed since the previous memo?")
        prev_stmt = (
            select(DecisionMemo)
            .where(DecisionMemo.instrument == synthesis.instrument)
            .order_by(DecisionMemo.created_at.desc())
            .limit(1)
        )
        prev_memo = (await session.execute(prev_stmt)).scalars().first()
        changes: List[str] = []
        prev_memo_id: Optional[str] = None

        curr_regime = synthesis.current_situation.get("market_regime", {}).get("regime", "UNKNOWN")
        curr_price = synthesis.current_situation.get("price_volume", {}).get("last_price")

        if prev_memo is not None:
            prev_memo_id = prev_memo.id
            if prev_memo.status != status.value:
                changes.append(f"Decision status changed from {prev_memo.status} to {status.value}.")
            prev_risk_status = (prev_memo.risk_panel_challenge or {}).get("risk_status")
            if prev_risk_status and prev_risk_status != risk_panel.risk_status.value:
                changes.append(f"Risk Panel verdict shifted from {prev_risk_status} to {risk_panel.risk_status.value}.")
            if prev_memo.stop_loss is not None and staged_trade is not None:
                if float(prev_memo.stop_loss) != staged_trade.stop_loss:
                    changes.append(f"Protective stop updated from {float(prev_memo.stop_loss):.2f} to {staged_trade.stop_loss:.2f}.")
            if not changes:
                changes.append(f"Posture unchanged ({status.value}); refreshed observations in regime {curr_regime} at {curr_price}.")
        else:
            changes.append("Initial decision memo recorded for this instrument.")

        proposed_action = synthesis.possible_actions[0] if synthesis.possible_actions else None
        entry_zone = staged_trade.entry_zone if staged_trade else None
        stop_loss = staged_trade.stop_loss if staged_trade else None
        targets = staged_trade.targets if staged_trade else []
        approval_status = staged_trade.approval_status if staged_trade else "NO_ORDER_STAGED"

        limitations = list(
            dict.fromkeys(
                synthesis.data_quality_warnings
                + risk_panel.unresolved_questions
                + ["Historical simulations and indicator alignments are probabilistic, never guaranteed."]
            )
        )

        md_lines = [
            f"# FINAL DECISION MEMO — {exchange}:{synthesis.instrument} ({synthesis.timeframe})",
            f"- **Memo ID:** `{memo_id}` | **Trace ID:** `{trace_id}` | **As Of:** `{now.isoformat()}`",
            f"- **Recommendation Status:** **{status.value}**",
            f"- **Risk Panel Status:** `{risk_panel.risk_status.value}` | **Human Approval Status:** `{approval_status}`",
            f"- **Data Quality:** `{synthesis.data_quality.value}` (Feed: `{synthesis.current_situation.get('data_status')}`)",
            "",
            "## 1. Market Situation Summary",
            synthesis.executive_summary,
            "",
            "## 2. Verified Facts vs Reported Claims",
            f"- **Verified Observations:** {len(synthesis.evidential_breakdown.get('verified_observation', []))} item(s)",
            f"- **Reported Claims / Untrusted Signals:** {len(synthesis.evidential_breakdown.get('source_reported_claim', []))} item(s)",
            f"- **Deterministic Calculations:** {len(synthesis.evidential_breakdown.get('deterministic_calculation', []))} item(s)",
            "",
            "## 3. Hypothesis & Deterministic Simulation Outcome",
        ]
        for hs in synthesis.hypotheses_and_simulations:
            h_obj = hs.get("hypothesis", {})
            s_obj = hs.get("simulation") or {}
            s_m = s_obj.get("metrics", {})
            md_lines.append(
                f"- **Iter {h_obj.get('iteration')} ({h_obj.get('status')}):** {h_obj.get('statement')} "
                f"| Return: `{s_m.get('total_return_pct', 0.0)}%`, Trades: `{s_m.get('total_trades', 0)}`"
            )

        md_lines.extend(
            [
                "",
                "## 4. Devil's Advocate & Risk Panel Challenge",
                f"- **Main Thesis:** {risk_panel.main_thesis}",
                f"- **Strongest Counter-Thesis:** {risk_panel.strongest_counter_thesis}",
                *[f"- **Key Risk:** {kr}" for kr in risk_panel.key_risks[:4]],
                "",
                "## 5. Opposing Viewpoints",
                *[f"- **{ov.perspective}:** {ov.interpretation}" for ov in risk_panel.opposing_viewpoints],
                "",
                "## 6. Staged Action & Invalidation Conditions",
                f"- **Action:** {proposed_action.get('description') if proposed_action else 'None'}",
                f"- **Entry Zone:** `{entry_zone}` | **Stop-Loss:** `{stop_loss}` | **Targets:** `{targets}`",
                *[f"- **Invalidation:** {inv}" for inv in synthesis.invalidation_conditions],
                "",
                "## 7. Changes Since Previous Memo",
                *[f"- {ch}" for ch in changes],
                "",
                "## 8. Data & Confidence Limitations",
                *[f"- {lim}" for lim in limitations[:5]],
            ]
        )
        markdown_memo = "\n".join(md_lines)

        row = DecisionMemo(
            id=memo_id,
            trace_id=trace_id,
            run_id=run_id,
            synthesis_id=synthesis.synthesis_id,
            staged_trade_id=staged_trade.staged_trade_id if staged_trade else None,
            previous_memo_id=prev_memo_id,
            instrument=synthesis.instrument,
            exchange=exchange,
            timeframe=synthesis.timeframe,
            status=status.value,
            market_situation_summary=synthesis.executive_summary,
            evidence_considered=synthesis.evidence_links,
            hypothesis_and_simulation=synthesis.hypotheses_and_simulations,
            risk_panel_challenge=synthesis.risk_panel,
            opposing_viewpoints=synthesis.opposing_viewpoints,
            proposed_action=proposed_action,
            entry_zone=entry_zone,
            stop_loss=stop_loss,
            targets=targets,
            invalidation_conditions=synthesis.invalidation_conditions,
            limitations=limitations,
            changes_since_previous_memo=changes,
            human_approval_status=approval_status,
            markdown_memo=markdown_memo,
        )
        session.add(row)
        await session.flush()

        return DecisionMemoContract(
            memo_id=memo_id,
            trace_id=trace_id,
            run_id=run_id,
            synthesis_id=synthesis.synthesis_id,
            staged_trade_id=staged_trade.staged_trade_id if staged_trade else None,
            previous_memo_id=prev_memo_id,
            instrument=synthesis.instrument,
            exchange=exchange,
            timeframe=synthesis.timeframe,
            status=status,
            market_situation_summary=synthesis.executive_summary,
            evidence_considered=synthesis.evidence_links,
            hypothesis_and_simulation=synthesis.hypotheses_and_simulations,
            risk_panel_challenge=synthesis.risk_panel,
            opposing_viewpoints=synthesis.opposing_viewpoints,
            proposed_action=proposed_action,
            entry_zone=entry_zone,
            stop_loss=stop_loss,
            targets=targets,
            invalidation_conditions=synthesis.invalidation_conditions,
            limitations=limitations,
            changes_since_previous_memo=changes,
            human_approval_status=approval_status,
            markdown_memo=markdown_memo,
            created_at=now,
        )


decision_memo_service = DecisionMemoService()
