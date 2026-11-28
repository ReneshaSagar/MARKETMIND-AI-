"""
Knowledge Synthesis Engine — Consolidated Output (Architecture Section 7.3)
Combines Quants/Tech Agent, Hypothesis Testing Loop, Devil's Advocate & Risk Panel,
and RAG Financial Knowledge into a persisted, traceable SynthesisContract.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.knowledge_synthesis.compilation import data_compiler
from marketmind.knowledge_synthesis.insights import insight_generator
from marketmind.models.architecture import SynthesisRecordModel
from marketmind.schemas.contracts import (
    DataQualityStatus,
    DecisionMemoStatus,
    EvidentialStatus,
    HypothesisStatus,
    HypothesisTestingLoopOutput,
    NewsAgentOutputContract,
    QuantsTechAgentOutputContract,
    RiskPanelContract,
    RiskPanelStatus,
    SynthesisContract,
)


class KnowledgeSynthesisEngine:
    """Central consolidation layer producing traceable market-intelligence synthesis."""

    @staticmethod
    def determine_posture(
        quants_output: QuantsTechAgentOutputContract,
        hypothesis_output: HypothesisTestingLoopOutput,
        risk_panel: RiskPanelContract,
    ) -> DecisionMemoStatus:
        # Fail safely on unavailable or stale data
        if quants_output.data_quality == DataQualityStatus.UNAVAILABLE:
            return DecisionMemoStatus.NO_TRADE
        if risk_panel.risk_status == RiskPanelStatus.REJECTED_BY_RISK:
            return DecisionMemoStatus.REJECTED_BY_RISK
        if quants_output.data_quality == DataQualityStatus.STALE:
            return DecisionMemoStatus.WAIT
        if risk_panel.risk_status == RiskPanelStatus.DEFERRED:
            return DecisionMemoStatus.WAIT

        hyp = hypothesis_output.final_hypothesis
        strat_mode = str(hyp.test_specification.get("strategy_mode", ""))

        if hyp.status == HypothesisStatus.SUPPORTED and risk_panel.risk_status in {
            RiskPanelStatus.APPROVED,
            RiskPanelStatus.QUALIFIED,
        }:
            if "SHORT" in strat_mode:
                return DecisionMemoStatus.SELL_CANDIDATE
            if "LONG" in strat_mode:
                return DecisionMemoStatus.BUY_CANDIDATE
            return DecisionMemoStatus.HOLD

        if hyp.status == HypothesisStatus.WEAKENED and risk_panel.risk_status == RiskPanelStatus.QUALIFIED:
            return DecisionMemoStatus.HUMAN_REVIEW_REQUIRED

        return DecisionMemoStatus.NO_TRADE

    async def synthesize(
        self,
        run_id: str,
        news_output: NewsAgentOutputContract,
        quants_output: QuantsTechAgentOutputContract,
        hypothesis_output: HypothesisTestingLoopOutput,
        risk_panel: RiskPanelContract,
        session: Optional[AsyncSession] = None,
    ) -> Tuple[SynthesisContract, DecisionMemoStatus]:
        synthesis_id = str(uuid.uuid4())
        as_of = datetime.now(timezone.utc)

        compiled = await data_compiler.compile(
            news_output=news_output,
            quants_output=quants_output,
            hypothesis_output=hypothesis_output,
            risk_panel=risk_panel,
            session=session,
        )

        posture = self.determine_posture(quants_output, hypothesis_output, risk_panel)

        sim = hypothesis_output.simulation_results[-1] if hypothesis_output.simulation_results else None
        sizing = sim.position_sizing_preview if sim else {}

        possible_actions: List[Dict[str, Any]] = [
            {
                "posture": posture.value,
                "evidential_status": EvidentialStatus.RECOMMENDATION_OR_ACTION.value,
                "description": self._describe_action(posture, quants_output.symbol, sizing, risk_panel),
                "sizing_preview": sizing if posture in {DecisionMemoStatus.BUY_CANDIDATE, DecisionMemoStatus.SELL_CANDIDATE} else None,
                "requires_human_approval_for_live": True,
            }
        ]
        compiled["evidential_breakdown"][EvidentialStatus.RECOMMENDATION_OR_ACTION.value].append(
            possible_actions[0]["description"]
        )

        insights = insight_generator.generate_insights(
            news_output=news_output,
            quants_output=quants_output,
            hypothesis_output=hypothesis_output,
            risk_panel=risk_panel,
            recommended_status=posture,
            evidence_ids=compiled["evidence_ids"],
        )

        ov_map = {ov.perspective: ov.model_dump() for ov in risk_panel.opposing_viewpoints}
        bullish_case = ov_map.get("BULLISH", {})
        bearish_case = ov_map.get("BEARISH", {})
        neutral_case = ov_map.get("NEUTRAL", {})

        data_warnings: List[str] = []
        if quants_output.data_status != "LIVE":
            data_warnings.append(
                f"Market prices originate from {quants_output.data_status} provider feed (not live exchange stream)."
            )
        if news_output.social_signals:
            data_warnings.append(
                f"{len(news_output.social_signals)} social signal(s) present and isolated as untrusted claims."
            )
        if compiled["preserved_conflicts"]:
            data_warnings.extend(compiled["preserved_conflicts"][:4])

        reassessment_conditions = [
            f"Regime shift away from {quants_output.market_regime.get('regime')}",
            "Arrival of new SEC EDGAR filing or confirmed material corporate disclosure",
            f"Price move > {settings.MAX_PRICE_DRIFT_PERCENT}% from observed reference {quants_output.price_volume_observations.get('last_price')}",
        ]

        exec_summary = (
            f"[{quants_output.exchange}:{quants_output.symbol} | {quants_output.timeframe}] "
            f"Consolidated posture: {posture.value}. "
            f"Observed at {quants_output.price_volume_observations.get('last_price')} ({quants_output.data_status}, quality={quants_output.data_quality.value}) "
            f"in {quants_output.market_regime.get('regime')}. "
            f"Hypothesis testing ({hypothesis_output.iterations_executed} iter) concluded '{hypothesis_output.final_hypothesis.status.value}'. "
            f"Devil's Advocate & Risk Panel verdict: '{risk_panel.risk_status.value}'. "
            f"Strongest counter-thesis: {risk_panel.strongest_counter_thesis}"
        )

        news_and_filings_payload = [
            *[{"kind": "verified_fact", **f} for f in news_output.extracted_facts],
            *[{"kind": "reported_claim", **c} for c in news_output.extracted_claims],
        ]

        hyp_and_sim_payload = []
        for idx, h in enumerate(hypothesis_output.all_tested_hypotheses):
            sim_item = hypothesis_output.simulation_results[idx] if idx < len(hypothesis_output.simulation_results) else None
            hyp_and_sim_payload.append(
                {
                    "hypothesis": h.model_dump(mode="json"),
                    "simulation": sim_item.model_dump(mode="json") if sim_item else None,
                }
            )

        current_situation = {
            "symbol": quants_output.symbol,
            "exchange": quants_output.exchange,
            "timeframe": quants_output.timeframe,
            "data_status": quants_output.data_status,
            "data_quality": quants_output.data_quality.value,
            "price_volume": quants_output.price_volume_observations,
            "market_regime": quants_output.market_regime,
            "news_to_price_alignment": quants_output.news_to_price_alignment,
            "preserved_conflicts": compiled["preserved_conflicts"],
            "rag_knowledge_sources": compiled["rag_sources"],
        }

        quant_payload = {
            "indicator_values": quants_output.indicator_values,
            "trend_and_structure": quants_output.trend_and_structure,
            "calculation_metadata": quants_output.calculation_metadata,
            "bullish_evidence": quants_output.bullish_evidence,
            "bearish_evidence": quants_output.bearish_evidence,
            "neutral_evidence": quants_output.neutral_evidence,
        }

        risk_panel_payload = {
            "review_id": risk_panel.review_id,
            "risk_status": risk_panel.risk_status.value,
            "main_thesis": risk_panel.main_thesis,
            "strongest_counter_thesis": risk_panel.strongest_counter_thesis,
            "key_risks": risk_panel.key_risks,
            "critical_challenges": [c.model_dump() for c in risk_panel.critical_challenges],
            "unresolved_questions": risk_panel.unresolved_questions,
            "risk_analysis": risk_panel.risk_analysis,
        }

        opposing_payload = [ov.model_dump() for ov in risk_panel.opposing_viewpoints]

        synthesis = SynthesisContract(
            schema_version=settings.CONTRACT_SCHEMA_VERSION,
            synthesis_id=synthesis_id,
            run_id=run_id,
            instrument=quants_output.symbol,
            timeframe=quants_output.timeframe,
            as_of=as_of,
            executive_summary=exec_summary,
            current_situation=current_situation,
            news_and_filings=news_and_filings_payload,
            quantitative_analysis=quant_payload,
            hypotheses_and_simulations=hyp_and_sim_payload,
            bullish_case=bullish_case,
            bearish_case=bearish_case,
            neutral_case=neutral_case,
            risk_panel=risk_panel_payload,
            opposing_viewpoints=opposing_payload,
            insights=insights,
            evidential_breakdown=compiled["evidential_breakdown"],
            possible_actions=possible_actions,
            reassessment_conditions=reassessment_conditions,
            invalidation_conditions=risk_panel.invalidation_conditions,
            evidence_ids=compiled["evidence_ids"],
            evidence_links=compiled["evidence_links"],
            data_quality_warnings=data_warnings,
            data_quality=quants_output.data_quality,
            human_review_required=True,
        )

        if session is not None:
            session.add(
                SynthesisRecordModel(
                    id=synthesis.synthesis_id,
                    schema_version=synthesis.schema_version,
                    run_id=run_id,
                    instrument=synthesis.instrument,
                    timeframe=synthesis.timeframe,
                    as_of=synthesis.as_of,
                    executive_summary=synthesis.executive_summary,
                    current_situation=synthesis.current_situation,
                    news_and_filings=synthesis.news_and_filings,
                    quantitative_analysis=synthesis.quantitative_analysis,
                    hypotheses_and_simulations=synthesis.hypotheses_and_simulations,
                    bullish_case=synthesis.bullish_case,
                    bearish_case=synthesis.bearish_case,
                    neutral_case=synthesis.neutral_case,
                    risk_panel=synthesis.risk_panel,
                    opposing_viewpoints=synthesis.opposing_viewpoints,
                    insights=[i.model_dump(mode="json") for i in synthesis.insights],
                    evidential_breakdown=synthesis.evidential_breakdown,
                    possible_actions=synthesis.possible_actions,
                    reassessment_conditions=synthesis.reassessment_conditions,
                    invalidation_conditions=synthesis.invalidation_conditions,
                    evidence_ids=synthesis.evidence_ids,
                    data_quality_warnings=synthesis.data_quality_warnings,
                    data_quality=synthesis.data_quality.value,
                    human_review_required=synthesis.human_review_required,
                )
            )
            await session.flush()

        return synthesis, posture

    @staticmethod
    def _describe_action(
        posture: DecisionMemoStatus,
        symbol: str,
        sizing: Dict[str, Any],
        risk_panel: RiskPanelContract,
    ) -> str:
        if posture in {DecisionMemoStatus.BUY_CANDIDATE, DecisionMemoStatus.SELL_CANDIDATE}:
            return (
                f"Stage {posture.value} for {symbol} ({sizing.get('side')} qty={sizing.get('recommended_quantity')} "
                f"near {sizing.get('reference_entry_price')}, stop={sizing.get('stop_loss')}, "
                f"target={sizing.get('primary_target')}) awaiting human review."
            )
        if posture == DecisionMemoStatus.REJECTED_BY_RISK:
            return f"Do NOT stage order for {symbol}; Risk Panel rejected proposal ({'; '.join(risk_panel.key_risks[:2])})."
        if posture == DecisionMemoStatus.HUMAN_REVIEW_REQUIRED:
            return f"Escalate {symbol} to human review due to qualified evidence and unresolved risk challenges."
        return f"Maintain {posture.value} on {symbol}; monitor reassessment triggers without committing capital."


knowledge_synthesis_engine = KnowledgeSynthesisEngine()
