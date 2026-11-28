"""
Data Compilation Stage (Architecture Section 7.1)
Compiles and reconciles Market observations, News & SEC filing evidence,
Quants/Tech analysis, Hypotheses, Simulation results, Devil's Advocate & Risk Panel,
and stored RAG financial knowledge while preserving conflicts and separating the
7 distinct Evidential Status categories.
"""

from typing import Any, Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.schemas.contracts import (
    AgentEvidenceContract,
    EvidentialStatus,
    HypothesisTestingLoopOutput,
    NewsAgentOutputContract,
    QuantsTechAgentOutputContract,
    RiskPanelContract,
)
from marketmind.services.rag import HybridRetriever


class DataCompiler:
    """Compiles multi-agent evidence and classifies every item by EvidentialStatus."""

    async def compile(
        self,
        news_output: NewsAgentOutputContract,
        quants_output: QuantsTechAgentOutputContract,
        hypothesis_output: HypothesisTestingLoopOutput,
        risk_panel: RiskPanelContract,
        session: Optional[AsyncSession] = None,
    ) -> Dict[str, Any]:
        all_evidence: List[AgentEvidenceContract] = (
            list(news_output.evidence_records)
            + list(quants_output.evidence_records)
            + list(hypothesis_output.evidence_records)
            + [risk_panel.evidence_record]
        )

        rag_sources: List[Dict[str, Any]] = []
        if session is not None:
            query = (
                f"{quants_output.symbol} {quants_output.market_regime.get('regime', '')} "
                f"risk management invalidation capital preservation"
            )
            rag_hits = await HybridRetriever.hybrid_retrieve(session, query, top_k=3)
            rag_sources = [r.to_dict() for r in rag_hits]

        # Explicitly partition into the 7 Evidential Status buckets required by Section 7.3
        evidential_breakdown: Dict[str, List[str]] = {
            EvidentialStatus.VERIFIED_OBSERVATION.value: [],
            EvidentialStatus.SOURCE_REPORTED_CLAIM.value: [],
            EvidentialStatus.DETERMINISTIC_CALCULATION.value: [],
            EvidentialStatus.SIMULATION_RESULT.value: [],
            EvidentialStatus.MODEL_INTERPRETATION.value: [],
            EvidentialStatus.FORWARD_LOOKING_SCENARIO.value: [],
            EvidentialStatus.RECOMMENDATION_OR_ACTION.value: [],
        }

        for ev in all_evidence:
            evidential_breakdown[ev.evidential_status.value].extend(ev.facts or [ev.summary])
            if ev.claims:
                evidential_breakdown[EvidentialStatus.SOURCE_REPORTED_CLAIM.value].extend(ev.claims)

        evidential_breakdown[EvidentialStatus.MODEL_INTERPRETATION.value].append(
            quants_output.news_to_price_alignment
        )
        for ov in risk_panel.opposing_viewpoints:
            evidential_breakdown[EvidentialStatus.FORWARD_LOOKING_SCENARIO.value].append(
                f"[{ov.perspective}] {ov.interpretation} (Trigger: {ov.trigger_or_confirmation})"
            )

        # Preserve all conflicting observations rather than discarding them
        preserved_conflicts: List[str] = []
        preserved_conflicts.extend(quants_output.conflicting_signals)
        for cs in news_output.conflicting_sources:
            preserved_conflicts.append(
                f"Conflicting reports: ({cs.get('positive_source')}) vs ({cs.get('negative_source')})"
            )
        if hypothesis_output.overfitting_and_sensitivity_concerns:
            preserved_conflicts.extend(hypothesis_output.overfitting_and_sensitivity_concerns)

        evidence_links = [
            {
                "evidence_id": ev.evidence_id,
                "producer": ev.producer,
                "evidence_type": ev.evidence_type.value,
                "evidential_status": ev.evidential_status.value,
                "instrument": ev.instrument,
                "timeframe": ev.timeframe,
                "observed_at": ev.observed_at.isoformat(),
                "source_name": ev.source.name,
                "source_url": ev.source.url,
                "summary": ev.summary,
                "data_quality": ev.data_quality.value,
            }
            for ev in all_evidence
        ]

        return {
            "all_evidence": all_evidence,
            "evidence_ids": [ev.evidence_id for ev in all_evidence],
            "evidence_links": evidence_links,
            "rag_sources": rag_sources,
            "evidential_breakdown": evidential_breakdown,
            "preserved_conflicts": preserved_conflicts,
        }


data_compiler = DataCompiler()
