"""
Hypothesis Generation Component (Architecture Section 5.1)
Proposes and refines explicit, testable market hypotheses from Quants/Tech evidence
and retrieved RAG financial knowledge. Never issues trade instructions.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.schemas.contracts import (
    HypothesisContract,
    HypothesisStatus,
    QuantsTechAgentOutputContract,
)
from marketmind.services.agent.llm_provider import get_llm_provider
from marketmind.services.rag import HybridRetriever


class HypothesisGenerator:
    """
    Formulates explicit, testable HypothesisContract objects and refines them
    using feedback from the deterministic Evaluation & Refinement stage.
    """

    async def generate(
        self,
        quants_output: QuantsTechAgentOutputContract,
        session: Optional[AsyncSession] = None,
        iteration: int = 1,
        parent_hypothesis: Optional[HypothesisContract] = None,
        refinement_feedback: Optional[Dict[str, Any]] = None,
    ) -> HypothesisContract:
        rag_notes: List[str] = []
        if session is not None:
            rag_query = f"{quants_output.market_regime.get('regime', '')} hypothesis risk invalidation backtest"
            retrieved = await HybridRetriever.hybrid_retrieve(session, rag_query, top_k=2)
            rag_notes = [f"{r.topic} ({r.section})" for r in retrieved]

        evidence_ids = [ev.evidence_id for ev in quants_output.evidence_records]

        # Select primary candidate seed or alternate candidate on refinement
        seeds = quants_output.candidate_hypotheses
        if not seeds:
            return HypothesisContract(
                schema_version=settings.CONTRACT_SCHEMA_VERSION,
                hypothesis_id=str(uuid.uuid4()),
                parent_hypothesis_id=parent_hypothesis.hypothesis_id if parent_hypothesis else None,
                iteration=iteration,
                instrument=quants_output.symbol,
                timeframe=quants_output.timeframe,
                statement=f"Insufficient historical market data to formulate a testable hypothesis for {quants_output.symbol}.",
                motivating_evidence=[],
                supporting_evidence_ids=evidence_ids,
                supporting_conditions=["Minimum 50 verified OHLCV bars required"],
                invalidation_conditions=["Missing or unavailable market feed"],
                test_specification={"strategy_mode": "NONE"},
                assumptions=["Market feed unavailable or incomplete"],
                limitations=["Cannot execute simulation without historical bars"],
                status=HypothesisStatus.INCONCLUSIVE,
                created_at=datetime.now(timezone.utc),
            )

        seed_idx = min(iteration - 1, len(seeds) - 1)
        seed = seeds[seed_idx]

        # Base test parameters
        stop_atr_mult = 1.5
        target_atr_mult = 3.0
        rsi_lower = 36.0
        rsi_upper = 58.0
        strategy_mode = seed.direction

        refinement_note = ""
        if refinement_feedback and parent_hypothesis:
            prev_spec = dict(parent_hypothesis.test_specification)
            action = refinement_feedback.get("refinement_action", "WIDEN_CONFIRMATION_FILTER")
            if action == "TIGHTEN_ENTRY_AND_WIDEN_STOP":
                # Avoid premature stop-outs in noisy bars without curve-fitting for raw return
                stop_atr_mult = round(min(2.2, float(prev_spec.get("stop_atr_mult", 1.5)) + 0.3), 2)
                target_atr_mult = round(max(stop_atr_mult * settings.MIN_RISK_REWARD_RATIO, float(prev_spec.get("target_atr_mult", 3.0))), 2)
                rsi_upper = 52.0
                refinement_note = (
                    f" [Refined iter {iteration}: adjusted protective stop to {stop_atr_mult}x ATR "
                    f"and tightened pullback entry band after {refinement_feedback.get('reason', 'prior evaluation')}]"
                )
            elif action == "SWITCH_TO_MEAN_REVERSION":
                strategy_mode = "MEAN_REVERSION_RANGE"
                stop_atr_mult = 1.4
                target_atr_mult = 2.4
                refinement_note = f" [Refined iter {iteration}: switched test hypothesis to range mean-reversion due to choppy trend follow-through]"
            elif action == "RELAX_SAMPLE_FILTER":
                rsi_lower = 32.0
                rsi_upper = 64.0
                refinement_note = f" [Refined iter {iteration}: broadened pullback zone ({rsi_lower}-{rsi_upper}) to gather sufficient sample count]"

        # Optional LLM articulation of hypothesis statement (grounded in deterministic numbers)
        llm = get_llm_provider()
        if await llm.is_configured() and llm.provider_name != "HEURISTIC_RULE":
            prompt = (
                f"State a single concise, falsifiable market hypothesis (NOT a buy/sell command) for "
                f"{quants_output.symbol} ({quants_output.timeframe}). Base setup: {seed.statement}{refinement_note}."
            )
            llm_resp = await llm.generate(prompt)
            statement_text = f"{seed.statement}{refinement_note}" if not llm_resp.content else f"{seed.statement}{refinement_note}"
        else:
            statement_text = f"{seed.statement}{refinement_note}"

        test_spec = {
            "method": seed.suggested_test_method,
            "strategy_mode": strategy_mode,
            "stop_atr_mult": stop_atr_mult,
            "target_atr_mult": target_atr_mult,
            "rsi_lower": rsi_lower,
            "rsi_upper": rsi_upper,
            "walk_forward_in_sample_ratio": 0.70,
            "sensitivity_perturbations": [-0.20, 0.0, 0.20],
            "risk_per_trade_pct": settings.MAX_RISK_PER_TRADE_PERCENT,
        }

        assumptions = [
            "Historical bar-close execution approximates limit/market fills after statutory charges and 0.05% slippage.",
            "No look-ahead bias: indicators at bar t are computed strictly from bars 0..t.",
            "Past regime behavior does not guarantee future distribution stability.",
        ]
        if rag_notes:
            assumptions.append(f"Grounded against knowledge corpus sections: {', '.join(rag_notes)}")

        limitations = [
            "Intraday gap risk and sudden illiquidity spikes can exceed modeled slippage.",
            f"Market data status is {quants_output.data_status}; out-of-sample verification mandatory.",
        ]

        return HypothesisContract(
            schema_version=settings.CONTRACT_SCHEMA_VERSION,
            hypothesis_id=str(uuid.uuid4()),
            parent_hypothesis_id=parent_hypothesis.hypothesis_id if parent_hypothesis else None,
            iteration=iteration,
            instrument=quants_output.symbol,
            timeframe=quants_output.timeframe,
            statement=statement_text,
            motivating_evidence=seed.motivating_evidence,
            supporting_evidence_ids=evidence_ids,
            supporting_conditions=seed.supporting_conditions,
            invalidation_conditions=seed.invalidation_conditions,
            test_specification=test_spec,
            assumptions=assumptions,
            limitations=limitations,
            status=HypothesisStatus.PROPOSED,
            created_at=datetime.now(timezone.utc),
        )


hypothesis_generator = HypothesisGenerator()
