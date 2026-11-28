"""
Insight Generation Stage (Architecture Section 7.2)
Generates structured insights across three distinct horizons:
1. operating_current: What is happening now, what changed, and what requires attention?
2. future: What plausible scenarios may develop, what could trigger them, and what would invalidate them?
3. operating_action_oriented: What actions or monitoring steps are justified by current evidence?
"""

from typing import Any, Dict, List
from marketmind.schemas.contracts import (
    DecisionMemoStatus,
    EvidentialStatus,
    HorizonInsightContract,
    HypothesisTestingLoopOutput,
    InsightHorizon,
    NewsAgentOutputContract,
    QuantsTechAgentOutputContract,
    RiskPanelContract,
)


class InsightGenerator:
    """Produces multi-horizon traceable insights from compiled evidence."""

    def generate_insights(
        self,
        news_output: NewsAgentOutputContract,
        quants_output: QuantsTechAgentOutputContract,
        hypothesis_output: HypothesisTestingLoopOutput,
        risk_panel: RiskPanelContract,
        recommended_status: DecisionMemoStatus,
        evidence_ids: List[str],
    ) -> List[HorizonInsightContract]:
        price = quants_output.price_volume_observations.get("last_price", 0.0)
        regime_name = quants_output.market_regime.get("regime", "UNCERTAIN_TRANSITION")
        hyp = hypothesis_output.final_hypothesis

        # 1. Operating / Current Horizon
        current_details = [
            f"{quants_output.exchange}:{quants_output.symbol} trades at {price} ({quants_output.data_status}) in {regime_name}.",
            quants_output.news_to_price_alignment,
            f"SEC EDGAR filings reviewed: {len(news_output.sec_filings)}; verified news facts: {len(news_output.extracted_facts)}; claims/untrusted signals: {len(news_output.extracted_claims)}.",
        ]
        if risk_panel.unresolved_questions:
            current_details.append(f"Requires attention: {risk_panel.unresolved_questions[0]}")

        insight_current = HorizonInsightContract(
            horizon=InsightHorizon.OPERATING_CURRENT,
            title=f"Current Market State — {quants_output.symbol} ({regime_name})",
            summary=(
                f"{quants_output.symbol} is in {regime_name} with data quality '{quants_output.data_quality.value}' "
                f"and Risk Panel status '{risk_panel.risk_status.value}'."
            ),
            details=current_details,
            triggers=[f"Data status: {quants_output.data_status}"],
            invalidations=["Feed disconnection or stale quote exceeding freshness threshold"],
            evidential_status=EvidentialStatus.VERIFIED_OBSERVATION,
            supporting_evidence_ids=evidence_ids[:4],
        )

        # 2. Future Horizon
        future_triggers = [ov.trigger_or_confirmation for ov in risk_panel.opposing_viewpoints]
        future_details = [
            f"Evaluated Hypothesis ({hyp.status.value}): {hyp.statement}",
            *[f"{ov.perspective} Scenario: {ov.interpretation}" for ov in risk_panel.opposing_viewpoints],
        ]
        insight_future = HorizonInsightContract(
            horizon=InsightHorizon.FUTURE,
            title=f"Forward Scenarios & Hypothesis Outlook ({hyp.status.value.upper()})",
            summary=(
                f"Primary hypothesis '{hyp.status.value}' after {hypothesis_output.iterations_executed} simulation iteration(s); "
                f"counter-thesis: {risk_panel.strongest_counter_thesis}"
            ),
            details=future_details,
            triggers=future_triggers,
            invalidations=risk_panel.invalidation_conditions,
            evidential_status=EvidentialStatus.FORWARD_LOOKING_SCENARIO,
            supporting_evidence_ids=evidence_ids,
        )

        # 3. Operating / Action-Oriented Horizon
        action_details = [
            f"Justified posture: {recommended_status.value}.",
            f"Risk Panel determination: {risk_panel.risk_status.value} (Human review required: {risk_panel.human_review_required}).",
            "Live execution remains disabled unless staged, risk-approved, and explicitly approved by a human operator.",
        ]
        insight_action = HorizonInsightContract(
            horizon=InsightHorizon.OPERATING_ACTION_ORIENTED,
            title=f"Action & Monitoring Posture — {recommended_status.value}",
            summary=f"Recommended posture is {recommended_status.value} subject to invalidation boundaries and human oversight.",
            details=action_details,
            triggers=["Explicit human review and fresh price/risk validation"],
            invalidations=risk_panel.invalidation_conditions,
            evidential_status=EvidentialStatus.RECOMMENDATION_OR_ACTION,
            supporting_evidence_ids=evidence_ids,
        )

        return [insight_current, insight_future, insight_action]


insight_generator = InsightGenerator()
