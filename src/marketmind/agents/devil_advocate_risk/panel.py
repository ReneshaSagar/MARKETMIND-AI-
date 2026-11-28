"""
Devil's Advocate & Risk Panel (Architecture Section 6)
Executes the 3-stage adversarial review pipeline:
1. Risk Analysis (RA)
2. Critical Thesis Challenge (TC)
3. Opposing Viewpoints (OV)
Capable of rejecting, qualifying, or deferring any proposed conclusion — never a rubber stamp.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.core.config import settings
from marketmind.core.exceptions import KillSwitchActiveException
from marketmind.models.architecture import EvidenceRecord, RiskPanelReview
from marketmind.schemas.contracts import (
    AgentEvidenceContract,
    DataQualityStatus,
    EvidenceSourceContract,
    EvidenceType,
    EvidentialStatus,
    HypothesisStatus,
    HypothesisTestingLoopOutput,
    NewsAgentOutputContract,
    OpposingViewpointContract,
    QuantsTechAgentOutputContract,
    RiskPanelContract,
    RiskPanelStatus,
    ThesisChallengeItem,
)
from marketmind.services.risk import risk_engine


class DevilAdvocateRiskPanel:
    """
    Adversarial Risk Panel that challenges proposed theses, runs deterministic risk checks,
    and generates explicit opposing interpretations before synthesis.
    """

    async def evaluate(
        self,
        news_output: NewsAgentOutputContract,
        quants_output: QuantsTechAgentOutputContract,
        hypothesis_output: HypothesisTestingLoopOutput,
        portfolio_summary: Optional[Dict[str, Any]] = None,
        sector: Optional[str] = None,
        session: Optional[AsyncSession] = None,
        run_id: Optional[str] = None,
    ) -> RiskPanelContract:
        review_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)

        hyp = hypothesis_output.final_hypothesis
        sim = hypothesis_output.simulation_results[-1] if hypothesis_output.simulation_results else None
        sizing = sim.position_sizing_preview if sim else {}
        ind = quants_output.indicator_values

        p_summary = portfolio_summary or {
            "total_capital": settings.MAX_CAPITAL_ALLOCATION,
            "cash_balance": settings.MAX_CAPITAL_ALLOCATION,
            "open_positions": [],
            "daily_pnl_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "sector_allocations": {},
        }

        # ==========================================
        # STAGE 1: RISK ANALYSIS (RA)
        # ==========================================
        kill_switch_blocked = False
        risk_check_dict: Dict[str, Any] = {
            "is_approved": False,
            "violations": [],
            "warnings": [],
        }

        if sizing and sizing.get("reference_entry_price") and sizing.get("stop_loss") and sizing.get("primary_target"):
            try:
                rc = risk_engine.validate_trade_proposal(
                    symbol=quants_output.symbol,
                    transaction_type=str(sizing.get("side", "BUY")),
                    proposed_price=float(sizing["reference_entry_price"]),
                    stop_loss=float(sizing["stop_loss"]),
                    target_price=float(sizing["primary_target"]),
                    requested_quantity=max(1, int(sizing.get("recommended_quantity", 1))),
                    portfolio_summary=p_summary,
                    sector=sector,
                )
                risk_check_dict = rc.to_dict()
            except KillSwitchActiveException as exc:
                kill_switch_blocked = True
                risk_check_dict = {
                    "is_approved": False,
                    "violations": [exc.message],
                    "warnings": [],
                    "recommended_quantity": 0,
                    "estimated_risk_amount": 0.0,
                    "risk_reward_ratio": 0.0,
                    "transaction_costs": {},
                }
        else:
            risk_check_dict = {
                "is_approved": False,
                "violations": ["No valid entry/stop/target parameters available for pre-trade sizing."],
                "warnings": [],
                "recommended_quantity": 0,
                "estimated_risk_amount": 0.0,
                "risk_reward_ratio": 0.0,
                "transaction_costs": {},
            }

        hist_vol = float(ind.get("historical_volatility", 0.0))
        rvol = float(ind.get("relative_volume", 1.0))
        volume = int(ind.get("volume", 0))
        last_price = float(ind.get("last_price", 0.0))
        turnover_est = last_price * volume
        order_notional = last_price * int(risk_check_dict.get("recommended_quantity", 0))
        liquidity_ratio = (order_notional / (turnover_est + 1e-9)) * 100.0 if turnover_est > 0 else 100.0

        gap_risk_level = "HIGH" if hist_vol > 0.35 else ("MODERATE" if hist_vol > 0.20 else "NORMAL")
        liquidity_risk = "ELEVATED" if liquidity_ratio > 2.0 or volume < 5000 else "ACCEPTABLE"

        risk_analysis = {
            "deterministic_risk_check": risk_check_dict,
            "kill_switch_active": kill_switch_blocked or risk_engine.is_kill_switch_active,
            "downside_and_gap_risk": {
                "gap_risk_level": gap_risk_level,
                "annualized_historical_volatility": hist_vol,
                "atr_14": ind.get("atr_14"),
            },
            "volatility_and_liquidity": {
                "liquidity_status": liquidity_risk,
                "order_pct_of_bar_turnover": round(liquidity_ratio, 4),
                "relative_volume": rvol,
            },
            "event_and_filing_risk": {
                "conflicting_news_count": len(news_output.conflicting_sources),
                "amended_sec_filings": sum(1 for f in news_output.sec_filings if f.is_amendment),
                "untrusted_social_signals_count": len(news_output.social_signals),
            },
            "data_quality": quants_output.data_quality.value,
            "data_status": quants_output.data_status,
            "simulation_limitations": hypothesis_output.limitations + hypothesis_output.overfitting_and_sensitivity_concerns,
        }

        # ==========================================
        # STAGE 2: CRITICAL THESIS CHALLENGE (TC)
        # ==========================================
        challenges: List[ThesisChallengeItem] = []

        # Q1: What evidence would prove this thesis wrong?
        challenges.append(
            ThesisChallengeItem(
                question="What evidence would prove this thesis wrong?",
                finding="; ".join(hyp.invalidation_conditions) or "Breach of structural support/resistance with expanding adverse volume.",
                severity="HIGH",
            )
        )

        # Q2: Is the apparent signal explained by stale, incomplete or misleading data?
        if quants_output.data_quality in {DataQualityStatus.STALE, DataQualityStatus.UNAVAILABLE}:
            dq_finding = f"CRITICAL: Market feed is {quants_output.data_quality.value} (status={quants_output.data_status}). Signals cannot be trusted for execution."
            dq_sev = "CRITICAL"
        elif quants_output.data_status != "LIVE":
            dq_finding = f"Observation relies on {quants_output.data_status} feed ({quants_output.data_quality.value}); verify against live exchange quote before live staging."
            dq_sev = "MEDIUM"
        else:
            dq_finding = "Market data passed freshness and bar-completeness checks."
            dq_sev = "LOW"
        challenges.append(
            ThesisChallengeItem(
                question="Is the apparent signal explained by stale, incomplete or misleading data?",
                finding=dq_finding,
                severity=dq_sev,
            )
        )

        # Q3: Is the move already extended?
        rsi_val = float(ind.get("rsi_14", 50.0))
        ema_20 = float(ind.get("ema_20", last_price or 1.0))
        dist_ema20_pct = abs(last_price - ema_20) / (ema_20 + 1e-9) * 100.0 if last_price else 0.0
        is_extended = rsi_val > 72.0 or rsi_val < 28.0 or dist_ema20_pct > 2.5
        challenges.append(
            ThesisChallengeItem(
                question="Is the move already extended?",
                finding=(
                    f"Move appears stretched (RSI14={rsi_val:.1f}, distance from EMA20={dist_ema20_pct:.2f}%); mean-reversion snapback risk is elevated."
                    if is_extended
                    else f"Price extension is moderate (RSI14={rsi_val:.1f}, {dist_ema20_pct:.2f}% from EMA20)."
                ),
                severity="HIGH" if is_extended else "LOW",
            )
        )

        # Q4: Is the strategy suitable for the current market regime?
        unsuitable = quants_output.market_regime.get("unsuitable_strategies", [])
        strat_mode = str(hyp.test_specification.get("strategy_mode", ""))
        regime_mismatch = (
            ("LONG" in strat_mode and "STRONG_BEARISH" in str(quants_output.market_regime.get("regime", "")))
            or ("SHORT" in strat_mode and "STRONG_BULLISH" in str(quants_output.market_regime.get("regime", "")))
            or ("ALL" in unsuitable)
        )
        challenges.append(
            ThesisChallengeItem(
                question="Is the strategy suitable for the current market regime?",
                finding=(
                    f"MISMATCH: Strategy '{strat_mode}' conflicts with regime '{quants_output.market_regime.get('regime')}'."
                    if regime_mismatch
                    else f"Strategy '{strat_mode}' aligns with regime '{quants_output.market_regime.get('regime')}'."
                ),
                severity="CRITICAL" if regime_mismatch else "LOW",
            )
        )

        # Q5: Does the hypothesis rely on an unsupported causal assumption?
        has_only_unverified_claims = len(news_output.extracted_facts) == 0 and len(news_output.extracted_claims) > 0
        challenges.append(
            ThesisChallengeItem(
                question="Does the hypothesis rely on an unsupported causal assumption?",
                finding=(
                    "External narrative consists of unconfirmed claims/commentary without verified filing/reporting facts; treat narrative causality as unproven."
                    if has_only_unverified_claims
                    else "Hypothesis is anchored in deterministic price/volume structure rather than unverified social narrative."
                ),
                severity="MEDIUM" if has_only_unverified_claims else "LOW",
            )
        )

        # Q6: Is there a simpler explanation for the observed movement?
        challenges.append(
            ThesisChallengeItem(
                question="Is there a simpler explanation for the observed movement?",
                finding=(
                    f"Low relative volume ({rvol:.2f}x) suggests ordinary intraday liquidity drift or passive index beta rather than institutional conviction."
                    if rvol < 1.1
                    else f"Relative volume ({rvol:.2f}x) exceeds baseline, though broad sector/index correlation could still explain part of the move."
                ),
                severity="MEDIUM" if rvol < 1.1 else "LOW",
            )
        )

        # Q7: Does the simulation contain bias or unrealistic execution assumptions?
        sim_concerns = hypothesis_output.overfitting_and_sensitivity_concerns
        challenges.append(
            ThesisChallengeItem(
                question="Does the simulation contain bias or unrealistic execution assumptions?",
                finding=(
                    "; ".join(sim_concerns)
                    if sim_concerns
                    else "Look-ahead bias prevented; statutory costs & 0.05% slippage modeled, though overnight gaps can exceed bar-close assumptions."
                ),
                severity="HIGH" if sim_concerns else "LOW",
            )
        )

        # ==========================================
        # STAGE 3: OPPOSING VIEWPOINTS (OV)
        # ==========================================
        pivots = quants_output.trend_and_structure.get("pivots", {})
        opposing_viewpoints = [
            OpposingViewpointContract(
                perspective="BULLISH",
                interpretation=(
                    f"Constructive structure holds if {quants_output.symbol} sustains bids above support "
                    f"({pivots.get('s1', last_price * 0.99):.2f}) with buyer absorption above VWAP ({ind.get('vwap', last_price):.2f})."
                ),
                supporting_points=quants_output.bullish_evidence[:4] or ["Potential stabilization near support"],
                trigger_or_confirmation=f"Sustained close above {pivots.get('r1', last_price * 1.01):.2f} on RVOL > 1.5x.",
            ),
            OpposingViewpointContract(
                perspective="BEARISH",
                interpretation=(
                    f"Apparent strength or bounce in {quants_output.symbol} may be a bull trap / distribution phase "
                    f"vulnerable to breakdown if overhead supply caps rallies."
                ),
                supporting_points=(
                    quants_output.bearish_evidence[:4]
                    + [c.finding for c in challenges if c.severity in {"HIGH", "CRITICAL"}][:2]
                )
                or ["Adverse macro/liquidity shock could invalidate support"],
                trigger_or_confirmation=f"High-volume breakdown below {pivots.get('s1', last_price * 0.99):.2f}.",
            ),
            OpposingViewpointContract(
                perspective="NEUTRAL",
                interpretation=(
                    "Signal-to-noise ratio may not justify deploying capital immediately; waiting for higher-conviction "
                    "confirmation preserves capital and avoids whipsaw transaction costs."
                ),
                supporting_points=(
                    quants_output.neutral_evidence[:2]
                    + quants_output.conflicting_signals[:2]
                    + [f"Hypothesis status: {hyp.status.value}"]
                ),
                trigger_or_confirmation="Stand aside (WAIT / NO_TRADE) until regime, volume, and OOS simulation align.",
            ),
        ]

        main_thesis = hyp.statement
        is_long_thesis = "SHORT" not in strat_mode
        strongest_counter = (
            opposing_viewpoints[1].interpretation if is_long_thesis else opposing_viewpoints[0].interpretation
        )

        supporting_ev = list(quants_output.bullish_evidence if is_long_thesis else quants_output.bearish_evidence)
        contradicting_ev = (
            list(quants_output.bearish_evidence if is_long_thesis else quants_output.bullish_evidence)
            + list(quants_output.conflicting_signals)
            + [c.finding for c in challenges if c.severity in {"MEDIUM", "HIGH", "CRITICAL"}]
        )

        key_risks: List[str] = []
        key_risks.extend(risk_check_dict.get("violations", []))
        if gap_risk_level != "NORMAL":
            key_risks.append(f"Gap risk classified as {gap_risk_level} (HistVol={hist_vol:.2%}).")
        if liquidity_risk != "ACCEPTABLE":
            key_risks.append(f"Liquidity risk is {liquidity_risk}.")
        if news_output.conflicting_sources:
            key_risks.append("Conflicting news reports detected across publishers.")
        key_risks.extend(sim_concerns)
        if not key_risks:
            key_risks.append("Standard market execution, gap, and regime-shift risk applies.")

        unresolved_questions: List[str] = []
        if quants_output.data_status != "LIVE":
            unresolved_questions.append(f"Does live exchange order-book depth confirm the {quants_output.data_status} quote?")
        if hyp.status != HypothesisStatus.SUPPORTED:
            unresolved_questions.append(f"Why did hypothesis testing conclude '{hyp.status.value}' instead of 'supported'?")
        if news_output.conflicting_sources:
            unresolved_questions.append("Which of the conflicting news reports will be corroborated by official exchange/SEC disclosures?")

        # Determine Panel Verdict (NEVER a rubber stamp)
        if (
            kill_switch_blocked
            or risk_engine.is_kill_switch_active
            or not risk_check_dict.get("is_approved", False)
            or quants_output.data_quality == DataQualityStatus.UNAVAILABLE
            or regime_mismatch
        ):
            risk_status = RiskPanelStatus.REJECTED_BY_RISK
        elif (
            quants_output.data_quality == DataQualityStatus.STALE
            or hyp.status in {HypothesisStatus.REJECTED, HypothesisStatus.INCONCLUSIVE}
            or bool( quants_output.conflicting_signals )
        ):
            risk_status = RiskPanelStatus.DEFERRED
        elif (
            quants_output.data_quality == DataQualityStatus.PARTIAL
            or hyp.status == HypothesisStatus.WEAKENED
            or is_extended
            or len(sim_concerns) > 0
        ):
            risk_status = RiskPanelStatus.QUALIFIED
        else:
            risk_status = RiskPanelStatus.APPROVED

        invalidation_conditions = list(
            dict.fromkeys(
                hyp.invalidation_conditions
                + ([f"Price breaches stop-loss {sizing['stop_loss']}"] if sizing.get("stop_loss") else [])
                + ["Data feed becomes stale or unavailable"]
            )
        )

        panel_ev = AgentEvidenceContract(
            schema_version=settings.CONTRACT_SCHEMA_VERSION,
            evidence_id=str(uuid.uuid4()),
            producer="devil_advocate_risk",
            evidence_type=EvidenceType.RISK_ASSESSMENT,
            evidential_status=EvidentialStatus.DETERMINISTIC_CALCULATION,
            instrument=quants_output.symbol,
            timeframe=quants_output.timeframe,
            observed_at=now,
            source=EvidenceSourceContract(name="DevilAdvocateRiskPanel/v1", url=""),
            summary=f"Risk Panel verdict: {risk_status.value} ({len(key_risks)} key risk(s), human_review_required=True)",
            facts=[
                f"Risk check approved: {risk_check_dict.get('is_approved')}",
                f"Gap risk: {gap_risk_level}, Liquidity: {liquidity_risk}",
                f"Hypothesis status reviewed: {hyp.status.value}",
            ],
            claims=[strongest_counter],
            limitations=unresolved_questions,
            payload={"review_id": review_id, "risk_status": risk_status.value},
            data_quality=quants_output.data_quality,
        )

        if session is not None:
            session.add(
                RiskPanelReview(
                    id=review_id,
                    run_id=run_id,
                    instrument=quants_output.symbol,
                    timeframe=quants_output.timeframe,
                    main_thesis=main_thesis,
                    strongest_counter_thesis=strongest_counter,
                    risk_analysis=risk_analysis,
                    critical_challenges=[c.model_dump() for c in challenges],
                    opposing_viewpoints=[ov.model_dump() for ov in opposing_viewpoints],
                    supporting_evidence=supporting_ev,
                    contradicting_evidence=contradicting_ev,
                    key_risks=key_risks,
                    invalidation_conditions=invalidation_conditions,
                    unresolved_questions=unresolved_questions,
                    risk_status=risk_status.value,
                    human_review_required=True,
                )
            )
            session.add(
                EvidenceRecord(
                    id=panel_ev.evidence_id,
                    schema_version=panel_ev.schema_version,
                    run_id=run_id,
                    producer=panel_ev.producer,
                    evidence_type=panel_ev.evidence_type.value,
                    evidential_status=panel_ev.evidential_status.value,
                    instrument=panel_ev.instrument,
                    timeframe=panel_ev.timeframe,
                    observed_at=panel_ev.observed_at,
                    source_name=panel_ev.source.name,
                    source_url=panel_ev.source.url,
                    summary=panel_ev.summary,
                    facts=panel_ev.facts,
                    claims=panel_ev.claims,
                    limitations=panel_ev.limitations,
                    payload=panel_ev.payload,
                    data_quality=panel_ev.data_quality.value,
                )
            )
            await session.flush()

        return RiskPanelContract(
            review_id=review_id,
            instrument=quants_output.symbol,
            timeframe=quants_output.timeframe,
            main_thesis=main_thesis,
            strongest_counter_thesis=strongest_counter,
            risk_analysis=risk_analysis,
            critical_challenges=challenges,
            opposing_viewpoints=opposing_viewpoints,
            supporting_evidence=supporting_ev,
            contradicting_evidence=contradicting_ev,
            key_risks=key_risks,
            invalidation_conditions=invalidation_conditions,
            unresolved_questions=unresolved_questions,
            risk_status=risk_status,
            human_review_required=True,
            evidence_record=panel_ev,
        )


devil_advocate_risk_panel = DevilAdvocateRiskPanel()
