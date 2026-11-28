"""
End-to-End Architecture Pipeline Orchestrator & Async Worker (Architecture Section 9)
Executes the complete 11-step evidence-to-decision workflow:
External Sources -> News Agent -> Quants/Tech Agent -> Hypothesis Testing Loop
-> Devil's Advocate & Risk Panel -> Knowledge Synthesis Engine
-> Dashboard + Live Trades Staging + Final Decision Memo + Alerts + Chatbot Context.
"""

from datetime import datetime, timezone
import time
from typing import Any, Dict, Optional
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.agents import (
    devil_advocate_risk_panel,
    news_agent_worker,
    quants_tech_agent_worker,
)
from marketmind.core.events import event_bus
from marketmind.core.logging import correlation_id_ctx, logger
from marketmind.data_sources.broker import broker_feed_service
from marketmind.data_sources.exchange import exchange_feed_service
from marketmind.hypothesis_testing import hypothesis_testing_loop
from marketmind.knowledge_synthesis import knowledge_synthesis_engine
from marketmind.models.agent import AgentDecision, AgentRun
from marketmind.outputs import (
    alerts_notification_service,
    decision_memo_service,
)
from marketmind.trading.staging import live_trades_staging_service


class ArchitecturePipelineOrchestrator:
    """Coordinates all 6 major architectural subsystems with persisted audit trails and events."""

    async def execute_pipeline(
        self,
        session: AsyncSession,
        symbol: str,
        exchange: str = "NSE",
        timeframe: str = "15m",
        stage_candidate_trade: bool = True,
        max_hypothesis_iterations: Optional[int] = None,
        portfolio_summary_override: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        start_time = time.time()
        trace_id = correlation_id_ctx.get() or f"trace-{uuid.uuid4().hex[:12]}"

        agent_run = AgentRun(
            run_type="ARCHITECTURE_PIPELINE",
            symbol=symbol.strip().upper(),
            status="RUNNING",
            tools_invoked=[],
            errors=[],
        )
        session.add(agent_run)
        await session.flush()
        run_id = agent_run.id

        stages_executed = []

        # Steps 1 & 2: External Data Sources -> News Agent Worker (News + Social + SEC EDGAR)
        stages_executed.append("NEWS_AGENT_WORKER")
        news_output = await news_agent_worker.run(
            symbol=symbol,
            session=session,
            run_id=run_id,
        )
        await event_bus.publish(
            "pipeline",
            {"type": "STAGE_COMPLETED", "run_id": run_id, "stage": "news_agent", "instrument": news_output.instrument},
        )

        # Step 3: Exchange/Broker Feeds + News Output -> Quants / Tech Agent Worker
        stages_executed.append("QUANTS_TECH_AGENT_WORKER")
        market_bundle = await exchange_feed_service.fetch_verified_market_bundle(
            symbol=symbol, exchange=exchange, timeframe=timeframe, limit=120
        )
        quants_output = await quants_tech_agent_worker.run(
            symbol=symbol,
            news_output=news_output,
            exchange=exchange,
            timeframe=timeframe,
            session=session,
            run_id=run_id,
            market_bundle_override=market_bundle,
        )
        await event_bus.publish(
            "pipeline",
            {"type": "STAGE_COMPLETED", "run_id": run_id, "stage": "quants_tech_agent", "instrument": quants_output.symbol},
        )

        # Portfolio context from Broker/Portfolio feed
        if portfolio_summary_override is not None:
            portfolio_summary = portfolio_summary_override
            portfolio_id = portfolio_summary.get("portfolio_id")
        else:
            account_ctx = await broker_feed_service.get_account_and_broker_status(session)
            portfolio_summary = account_ctx["portfolio"]
            portfolio_id = portfolio_summary.get("portfolio_id")

        initial_capital = float(portfolio_summary.get("total_equity") or portfolio_summary.get("cash_balance") or 1000000.0)

        # Steps 4, 5 & 6: Hypothesis Generation -> Deterministic Simulation -> Evaluation & Refinement Loop
        stages_executed.append("HYPOTHESIS_TESTING_LOOP")
        hypothesis_output = await hypothesis_testing_loop.run_loop(
            quants_output=quants_output,
            candles=market_bundle["candles"],
            initial_capital=initial_capital,
            max_iterations=max_hypothesis_iterations,
            session=session,
            run_id=run_id,
        )
        await event_bus.publish(
            "pipeline",
            {
                "type": "STAGE_COMPLETED",
                "run_id": run_id,
                "stage": "hypothesis_testing",
                "status": hypothesis_output.final_hypothesis.status.value,
                "iterations": hypothesis_output.iterations_executed,
            },
        )

        # Steps 7 & 8: Devil's Advocate & Risk Panel (RA -> TC -> OV)
        stages_executed.append("DEVIL_ADVOCATE_RISK_PANEL")
        risk_panel = await devil_advocate_risk_panel.evaluate(
            news_output=news_output,
            quants_output=quants_output,
            hypothesis_output=hypothesis_output,
            portfolio_summary=portfolio_summary,
            session=session,
            run_id=run_id,
        )
        await event_bus.publish(
            "pipeline",
            {
                "type": "STAGE_COMPLETED",
                "run_id": run_id,
                "stage": "devil_advocate_risk_panel",
                "risk_status": risk_panel.risk_status.value,
            },
        )

        # Step 9: Knowledge Synthesis Engine (DC -> IG -> OUT)
        stages_executed.append("KNOWLEDGE_SYNTHESIS_ENGINE")
        synthesis, posture = await knowledge_synthesis_engine.synthesize(
            run_id=run_id,
            news_output=news_output,
            quants_output=quants_output,
            hypothesis_output=hypothesis_output,
            risk_panel=risk_panel,
            session=session,
        )

        # Step 10 & 11: Downstream Outputs — Live Trades Staging -> Final Decision Memo -> Alerts
        staged_trade = None
        if stage_candidate_trade:
            stages_executed.append("LIVE_TRADES_STAGING")
            staged_trade = await live_trades_staging_service.stage_from_synthesis(
                session=session,
                synthesis=synthesis,
                posture=posture,
                risk_panel=risk_panel,
                portfolio_id=portfolio_id,
            )

        stages_executed.append("FINAL_DECISION_MEMO")
        decision_memo = await decision_memo_service.create_memo(
            session=session,
            run_id=run_id,
            trace_id=trace_id,
            synthesis=synthesis,
            status=posture,
            risk_panel=risk_panel,
            staged_trade=staged_trade,
        )

        stages_executed.append("ALERTS_AND_NOTIFICATIONS")
        emitted_alerts = await alerts_notification_service.emit_pipeline_alerts(
            session=session,
            synthesis=synthesis,
            memo=decision_memo,
            staged_trade=staged_trade,
        )

        # Persist backwards-compatible AgentDecision record linked to run_id
        sim_last = hypothesis_output.simulation_results[-1] if hypothesis_output.simulation_results else None
        sizing = sim_last.position_sizing_preview if sim_last else {}
        entry_zone_dict = staged_trade.entry_zone if staged_trade else (
            {
                "low": round(float(sizing["reference_entry_price"]) * 0.998, 2),
                "high": round(float(sizing["reference_entry_price"]) * 1.002, 2),
            }
            if sizing.get("reference_entry_price") and posture.value in {"BUY_CANDIDATE", "SELL_CANDIDATE"}
            else None
        )
        stop_val = staged_trade.stop_loss if staged_trade else (
            sizing.get("stop_loss") if posture.value in {"BUY_CANDIDATE", "SELL_CANDIDATE"} else None
        )
        targets_val = staged_trade.targets if staged_trade else (
            [sizing["primary_target"]] if sizing.get("primary_target") and posture.value in {"BUY_CANDIDATE", "SELL_CANDIDATE"} else []
        )
        rr_val = sizing.get("risk_reward_ratio") if posture.value in {"BUY_CANDIDATE", "SELL_CANDIDATE"} else None

        # Calibrate confidence conservatively from deterministic regime, OOS, and risk panel status
        reg_conf = float(quants_output.market_regime.get("confidence", 0.5))
        if posture.value in {"NO_TRADE", "REJECTED_BY_RISK", "WAIT"}:
            calibrated_conf = round(min(0.65, reg_conf), 2)
        elif risk_panel.risk_status.value == "APPROVED":
            calibrated_conf = round(min(0.85, 0.55 + reg_conf * 0.30), 2)
        else:
            calibrated_conf = round(min(0.75, 0.45 + reg_conf * 0.25), 2)

        agent_decision = AgentDecision(
            run_id=run_id,
            symbol=quants_output.symbol,
            exchange=quants_output.exchange,
            decision=posture.value,
            market_regime=str(quants_output.market_regime.get("regime", "UNCERTAIN_TRANSITION")),
            timeframe=timeframe,
            entry_low=entry_zone_dict["low"] if entry_zone_dict else None,
            entry_high=entry_zone_dict["high"] if entry_zone_dict else None,
            stop_loss=stop_val,
            targets=targets_val,
            risk_reward=rr_val,
            confidence=calibrated_conf,
            bullish_evidence=quants_output.bullish_evidence,
            bearish_evidence=quants_output.bearish_evidence,
            neutral_evidence=quants_output.neutral_evidence,
            news_context=[ev.summary for ev in news_output.evidence_records[:5]],
            rag_sources=synthesis.current_situation.get("rag_knowledge_sources", []),
            invalidation_conditions=synthesis.invalidation_conditions,
            data_quality=synthesis.data_quality.value.upper(),
            human_approval_required=True,
            reasoning=decision_memo.markdown_memo,
            limitations=decision_memo.limitations,
        )
        session.add(agent_decision)

        elapsed_ms = (time.time() - start_time) * 1000.0
        agent_run.status = "COMPLETED"
        agent_run.end_time = datetime.now(timezone.utc)
        agent_run.tools_invoked = stages_executed
        agent_run.execution_time_ms = round(elapsed_ms, 2)

        await session.commit()
        await session.refresh(agent_decision)

        await event_bus.publish(
            "dashboard",
            {
                "type": "PIPELINE_SYNTHESIS_READY",
                "run_id": run_id,
                "instrument": quants_output.symbol,
                "synthesis_id": synthesis.synthesis_id,
                "memo_id": decision_memo.memo_id,
                "status": posture.value,
            },
        )
        logger.info(
            f"Architecture pipeline completed for {quants_output.symbol} in {elapsed_ms:.1f}ms -> {posture.value}"
        )

        return {
            "run_id": run_id,
            "trace_id": trace_id,
            "decision_id": agent_decision.id,
            "execution_time_ms": round(elapsed_ms, 2),
            "news_agent": news_output.model_dump(mode="json"),
            "quants_tech_agent": quants_output.model_dump(mode="json"),
            "hypothesis_testing": hypothesis_output.model_dump(mode="json"),
            "risk_panel": risk_panel.model_dump(mode="json"),
            "synthesis": synthesis.model_dump(mode="json"),
            "staged_trade": staged_trade.model_dump(mode="json") if staged_trade else None,
            "decision_memo": decision_memo.model_dump(mode="json"),
            "alerts_emitted": emitted_alerts,
            # Legacy-compatible top-level summary fields for /agent/analyze
            "symbol": quants_output.symbol,
            "exchange": quants_output.exchange,
            "decision": posture.value,
            "market_regime": str(quants_output.market_regime.get("regime", "UNCERTAIN_TRANSITION")),
            "regime_confidence": reg_conf,
            "timeframe": timeframe,
            "entry_zone": entry_zone_dict,
            "stop_loss": stop_val,
            "targets": targets_val,
            "risk_reward": rr_val,
            "confidence": calibrated_conf,
            "bullish_evidence": quants_output.bullish_evidence,
            "bearish_evidence": quants_output.bearish_evidence,
            "neutral_evidence": quants_output.neutral_evidence,
            "news_context": [ev.summary for ev in news_output.evidence_records[:5]],
            "rag_sources": synthesis.current_situation.get("rag_knowledge_sources", []),
            "invalidation_conditions": synthesis.invalidation_conditions,
            "data_quality": synthesis.data_quality.value.upper(),
            "human_approval_required": True,
            "reasoning": decision_memo.markdown_memo,
            "limitations": decision_memo.limitations,
        }


architecture_pipeline_orchestrator = ArchitecturePipelineOrchestrator()
