"""
Evaluation & Refinement Loop (Architecture Section 5.3)
Compares testable hypotheses against deterministic simulation results,
identifies overfitting and parameter sensitivity concerns, records failed as well
as supported hypotheses, and drives bounded iterative refinement (HG -> SIM -> ER -> HG).
"""

import time
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.hypothesis_testing.generation import hypothesis_generator
from marketmind.hypothesis_testing.simulation import deterministic_simulation_engine
from marketmind.models.architecture import HypothesisRecordModel
from marketmind.schemas.contracts import (
    AgentEvidenceContract,
    HypothesisContract,
    HypothesisStatus,
    HypothesisTestingLoopOutput,
    QuantsTechAgentOutputContract,
    SimulationResultContract,
)
from marketmind.services.market_data.base import MarketCandleDTO


class HypothesisEvaluatorAndLoop:
    """
    Executes the bounded Hypothesis Testing feedback loop:
    Hypothesis Generation -> Deterministic Simulation -> Evaluation & Refinement.
    """

    @staticmethod
    def evaluate_single(
        hypothesis: HypothesisContract,
        sim_result: SimulationResultContract,
    ) -> Tuple[HypothesisStatus, List[str], Optional[Dict[str, Any]]]:
        metrics = sim_result.metrics
        wf = sim_result.walk_forward_evaluation
        sens = sim_result.parameter_sensitivity

        total_trades = int(metrics.get("total_trades", 0))
        total_ret = float(metrics.get("total_return_pct", 0.0))
        expectancy = float(metrics.get("expectancy", 0.0))
        max_dd = float(metrics.get("max_drawdown_pct", 0.0))
        oos_ret = float(wf.get("out_of_sample_return_pct", 0.0))
        is_ret = float(wf.get("in_sample_return_pct", 0.0))
        is_fragile = bool(sens.get("is_fragile", False))
        non_neg_grid = float(sens.get("non_negative_grid_fraction", 0.0))

        concerns: List[str] = []

        if total_trades == 0:
            concerns.append("Zero trades triggered under current entry conditions; hypothesis could not be empirically falsified.")
            return (
                HypothesisStatus.INCONCLUSIVE,
                concerns,
                {"refinement_action": "RELAX_SAMPLE_FILTER", "reason": "zero_trades_triggered"},
            )

        if total_trades < settings.HYPOTHESIS_MIN_SAMPLE_TRADES:
            concerns.append(
                f"Low sample size ({total_trades} trade(s) < minimum {settings.HYPOTHESIS_MIN_SAMPLE_TRADES}); statistical significance is limited."
            )

        # Overfitting check: positive in-sample return that collapses out-of-sample
        if is_ret > 0.5 and oos_ret < -0.5:
            concerns.append(
                f"Walk-forward degradation detected (In-Sample {is_ret:.2f}% vs Out-of-Sample {oos_ret:.2f}%)."
            )

        if is_fragile or non_neg_grid < settings.HYPOTHESIS_SENSITIVITY_TOLERANCE:
            concerns.append(
                f"Parameter sensitivity concern: only {non_neg_grid * 100:.0f}% of +/-20% parameter perturbations remained non-negative."
            )

        # Status classification
        if total_ret < -1.5 or max_dd > settings.MAX_PORTFOLIO_DRAWDOWN_PERCENT:
            concerns.append(f"Simulation showed negative performance ({total_ret:.2f}%) or excessive drawdown ({max_dd:.2f}%).")
            return (
                HypothesisStatus.REJECTED,
                concerns,
                {"refinement_action": "SWITCH_TO_MEAN_REVERSION", "reason": "negative_return_or_drawdown"},
            )

        if total_ret >= 0.0 and expectancy >= 0.0 and oos_ret >= -0.35 and not is_fragile and total_trades >= settings.HYPOTHESIS_MIN_SAMPLE_TRADES:
            return HypothesisStatus.SUPPORTED, concerns, None

        if total_ret >= 0.0 and total_trades < settings.HYPOTHESIS_MIN_SAMPLE_TRADES:
            return (
                HypothesisStatus.INCONCLUSIVE,
                concerns,
                {"refinement_action": "RELAX_SAMPLE_FILTER", "reason": "insufficient_trade_sample"},
            )

        concerns.append("Mixed simulation outcome (positive/flat in parts of grid, weakened by OOS or sensitivity).")
        return (
            HypothesisStatus.WEAKENED,
            concerns,
            {"refinement_action": "TIGHTEN_ENTRY_AND_WIDEN_STOP", "reason": "weakened_by_noise_or_sensitivity"},
        )

    async def run_loop(
        self,
        quants_output: QuantsTechAgentOutputContract,
        candles: List[MarketCandleDTO],
        initial_capital: float = 1000000.0,
        max_iterations: Optional[int] = None,
        session: Optional[AsyncSession] = None,
        run_id: Optional[str] = None,
    ) -> HypothesisTestingLoopOutput:
        max_iters = max(1, min(max_iterations or settings.HYPOTHESIS_MAX_ITERATIONS, 5))
        start_ms = time.time() * 1000.0

        all_hypotheses: List[HypothesisContract] = []
        all_simulations: List[SimulationResultContract] = []
        all_evidence: List[AgentEvidenceContract] = []
        accumulated_concerns: List[str] = []

        parent_hyp: Optional[HypothesisContract] = None
        feedback: Optional[Dict[str, Any]] = None
        termination_reason = "max_iterations_reached"

        for iteration in range(1, max_iters + 1):
            elapsed_ms = (time.time() * 1000.0) - start_ms
            if iteration > 1 and elapsed_ms >= settings.HYPOTHESIS_MAX_DURATION_MS:
                termination_reason = "time_limit_reached"
                break

            hyp = await hypothesis_generator.generate(
                quants_output=quants_output,
                session=session,
                iteration=iteration,
                parent_hypothesis=parent_hyp,
                refinement_feedback=feedback,
            )

            if not candles or hyp.test_specification.get("strategy_mode") == "NONE":
                hyp.status = HypothesisStatus.INCONCLUSIVE
                all_hypotheses.append(hyp)
                await self._persist_hypothesis(session, hyp, run_id, {"reason": "no_candles"})
                termination_reason = "insufficient_market_data"
                break

            sim_res = await deterministic_simulation_engine.simulate_hypothesis(
                hypothesis=hyp,
                candles=candles,
                data_status=quants_output.data_status,
                initial_capital=initial_capital,
                session=session,
                run_id=run_id,
            )

            status, concerns, next_feedback = self.evaluate_single(hyp, sim_res)
            hyp.status = status
            for c in concerns:
                if c not in accumulated_concerns:
                    accumulated_concerns.append(c)

            await self._persist_hypothesis(
                session,
                hyp,
                run_id,
                {
                    "simulation_run_id": sim_res.simulation_run_id,
                    "status": status.value,
                    "concerns": concerns,
                },
            )

            all_hypotheses.append(hyp)
            all_simulations.append(sim_res)
            all_evidence.append(sim_res.evidence_record)

            if status == HypothesisStatus.SUPPORTED:
                termination_reason = "hypothesis_supported"
                break

            if iteration == max_iters or next_feedback is None:
                termination_reason = "max_iterations_reached"
                break

            parent_hyp = hyp
            feedback = next_feedback

        # Select best validated hypothesis (prefer SUPPORTED, otherwise final refined hypothesis)
        supported_list = [h for h in all_hypotheses if h.status == HypothesisStatus.SUPPORTED]
        final_hyp = supported_list[-1] if supported_list else all_hypotheses[-1]

        limitations = [
            "Backtest and walk-forward evaluations reflect historical bar distributions, never guaranteed future profit.",
            f"Tested across {len(all_hypotheses)} bounded iteration(s) ({termination_reason}).",
        ]
        if quants_output.data_status != "LIVE":
            limitations.append(f"Simulation ran on {quants_output.data_status} market candles.")

        return HypothesisTestingLoopOutput(
            instrument=quants_output.symbol,
            timeframe=quants_output.timeframe,
            iterations_executed=len(all_hypotheses),
            termination_reason=termination_reason,
            final_hypothesis=final_hyp,
            all_tested_hypotheses=all_hypotheses,
            simulation_results=all_simulations,
            overfitting_and_sensitivity_concerns=accumulated_concerns,
            limitations=limitations,
            evidence_records=all_evidence,
        )

    @staticmethod
    async def _persist_hypothesis(
        session: Optional[AsyncSession],
        hyp: HypothesisContract,
        run_id: Optional[str],
        eval_summary: Dict[str, Any],
    ) -> None:
        if session is None:
            return
        session.add(
            HypothesisRecordModel(
                id=hyp.hypothesis_id,
                schema_version=hyp.schema_version,
                run_id=run_id,
                parent_hypothesis_id=hyp.parent_hypothesis_id,
                iteration=hyp.iteration,
                instrument=hyp.instrument,
                timeframe=hyp.timeframe,
                statement=hyp.statement,
                motivating_evidence=hyp.motivating_evidence,
                supporting_evidence_ids=hyp.supporting_evidence_ids,
                supporting_conditions=hyp.supporting_conditions,
                invalidation_conditions=hyp.invalidation_conditions,
                test_specification=hyp.test_specification,
                assumptions=hyp.assumptions,
                limitations=hyp.limitations,
                status=hyp.status.value,
                evaluation_summary=eval_summary,
            )
        )
        await session.flush()


hypothesis_testing_loop = HypothesisEvaluatorAndLoop()
