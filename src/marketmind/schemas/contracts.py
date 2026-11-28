"""
Versioned Data Contracts for MARKETMIND AI Architecture
Implements strict Pydantic v2 validation for Section 12 Key Data Contracts
and all subsystem boundaries (News Agent, Quants/Tech Agent, Hypothesis Loop,
Devil's Advocate & Risk Panel, Knowledge Synthesis Engine, and Downstream Outputs).
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class DataQualityStatus(str, Enum):
    VERIFIED = "verified"
    PARTIAL = "partial"
    STALE = "stale"
    UNAVAILABLE = "unavailable"


class EvidenceType(str, Enum):
    NEWS = "news"
    FILING = "filing"
    MARKET_OBSERVATION = "market_observation"
    CALCULATION = "calculation"
    SIMULATION = "simulation"
    RISK_ASSESSMENT = "risk_assessment"


class EvidentialStatus(str, Enum):
    """Section 7.3: Seven distinct evidential classes that must never be conflated."""
    VERIFIED_OBSERVATION = "verified_observation"
    SOURCE_REPORTED_CLAIM = "source_reported_claim"
    DETERMINISTIC_CALCULATION = "deterministic_calculation"
    SIMULATION_RESULT = "simulation_result"
    MODEL_INTERPRETATION = "model_interpretation"
    FORWARD_LOOKING_SCENARIO = "forward_looking_scenario"
    RECOMMENDATION_OR_ACTION = "recommendation_or_action"


class HypothesisStatus(str, Enum):
    PROPOSED = "proposed"
    TESTING = "testing"
    SUPPORTED = "supported"
    WEAKENED = "weakened"
    INCONCLUSIVE = "inconclusive"
    REJECTED = "rejected"


class RiskPanelStatus(str, Enum):
    APPROVED = "APPROVED"
    QUALIFIED = "QUALIFIED"
    DEFERRED = "DEFERRED"
    REJECTED_BY_RISK = "REJECTED_BY_RISK"


class DecisionMemoStatus(str, Enum):
    BUY_CANDIDATE = "BUY_CANDIDATE"
    SELL_CANDIDATE = "SELL_CANDIDATE"
    HOLD = "HOLD"
    WAIT = "WAIT"
    NO_TRADE = "NO_TRADE"
    REJECTED_BY_RISK = "REJECTED_BY_RISK"
    HUMAN_REVIEW_REQUIRED = "HUMAN_REVIEW_REQUIRED"


class InsightHorizon(str, Enum):
    OPERATING_CURRENT = "operating_current"
    FUTURE = "future"
    OPERATING_ACTION_ORIENTED = "operating_action_oriented"


class EvidenceSourceContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    url: str = ""


class AgentEvidenceContract(BaseModel):
    """Section 12: Agent evidence record contract."""
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    evidence_id: str
    producer: str
    evidence_type: EvidenceType
    evidential_status: EvidentialStatus = EvidentialStatus.VERIFIED_OBSERVATION
    instrument: Optional[str] = None
    timeframe: Optional[str] = None
    observed_at: datetime
    source: EvidenceSourceContract
    summary: str
    facts: List[str] = Field(default_factory=list)
    claims: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    payload: Dict[str, Any] = Field(default_factory=dict)
    data_quality: DataQualityStatus = DataQualityStatus.VERIFIED


class SecFilingContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filing_id: str
    cik: str
    symbol: Optional[str] = None
    company_name: str
    filing_type: str
    accession_number: str
    filing_version: str = "original"
    is_amendment: bool = False
    amendment_of_accession: Optional[str] = None
    filing_date: datetime
    retrieved_at: datetime
    source_url: str
    structured_facts: Dict[str, Any] = Field(default_factory=dict)
    unstructured_summary: str = ""
    material_events: List[str] = Field(default_factory=list)
    risk_disclosures: List[str] = Field(default_factory=list)
    data_quality: DataQualityStatus = DataQualityStatus.VERIFIED


class SocialSignalContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signal_id: str
    platform: str
    external_post_id: str
    author: str
    content: str
    url: str
    published_at: datetime
    retrieved_at: datetime
    symbols: List[str] = Field(default_factory=list)
    signal_category: str = "unverified_claim"
    trust_level: str = "untrusted_signal"


class NewsAgentOutputContract(BaseModel):
    """Section 4.1: Structured News Agent output."""
    model_config = ConfigDict(extra="forbid")

    instrument: Optional[str] = None
    retrieved_at: datetime
    summary: str
    relevant_companies: List[str] = Field(default_factory=list)
    relevant_symbols: List[str] = Field(default_factory=list)
    relevant_sectors: List[str] = Field(default_factory=list)
    event_classifications: List[str] = Field(default_factory=list)
    extracted_facts: List[Dict[str, Any]] = Field(default_factory=list)
    extracted_claims: List[Dict[str, Any]] = Field(default_factory=list)
    sec_filings: List[SecFilingContract] = Field(default_factory=list)
    social_signals: List[SocialSignalContract] = Field(default_factory=list)
    corroborating_sources: List[Dict[str, str]] = Field(default_factory=list)
    conflicting_sources: List[Dict[str, str]] = Field(default_factory=list)
    potential_market_relevance: str
    verification_metadata: Dict[str, Any] = Field(default_factory=dict)
    evidence_records: List[AgentEvidenceContract] = Field(default_factory=list)


class CandidateHypothesisSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    direction: str  # BULLISH_BREAKOUT, BEARISH_BREAKDOWN, SUPPORTED_REVERSAL, MEAN_REVERSION, RANGE_HOLD
    statement: str
    motivating_evidence: List[str] = Field(default_factory=list)
    supporting_conditions: List[str] = Field(default_factory=list)
    invalidation_conditions: List[str] = Field(default_factory=list)
    suggested_test_method: str = "walk_forward_backtest_with_sensitivity"


class QuantsTechAgentOutputContract(BaseModel):
    """Section 4.2: Structured Quants / Tech Agent output."""
    model_config = ConfigDict(extra="forbid")

    symbol: str
    exchange: str
    timeframe: str
    observed_at: datetime
    data_status: str  # LIVE, DELAYED, HISTORICAL, SIMULATED, UNAVAILABLE
    data_quality: DataQualityStatus
    price_volume_observations: Dict[str, Any]
    indicator_values: Dict[str, Any]
    calculation_metadata: Dict[str, Any]
    trend_and_structure: Dict[str, Any]
    market_regime: Dict[str, Any]
    relevant_news_links: List[Dict[str, str]] = Field(default_factory=list)
    news_to_price_alignment: str
    bullish_evidence: List[str] = Field(default_factory=list)
    bearish_evidence: List[str] = Field(default_factory=list)
    neutral_evidence: List[str] = Field(default_factory=list)
    conflicting_signals: List[str] = Field(default_factory=list)
    candidate_hypotheses: List[CandidateHypothesisSeed] = Field(default_factory=list)
    evidence_records: List[AgentEvidenceContract] = Field(default_factory=list)


class HypothesisContract(BaseModel):
    """Section 12 & Section 5.1: Testable Hypothesis record."""
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    hypothesis_id: str
    parent_hypothesis_id: Optional[str] = None
    iteration: int = 1
    instrument: str
    timeframe: str
    statement: str
    motivating_evidence: List[str] = Field(default_factory=list)
    supporting_evidence_ids: List[str] = Field(default_factory=list)
    supporting_conditions: List[str] = Field(default_factory=list)
    invalidation_conditions: List[str] = Field(default_factory=list)
    test_specification: Dict[str, Any] = Field(default_factory=dict)
    assumptions: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    status: HypothesisStatus = HypothesisStatus.PROPOSED
    created_at: datetime


class SimulationResultContract(BaseModel):
    """Section 5.2: Deterministic Simulation Engine output."""
    model_config = ConfigDict(extra="forbid")

    simulation_run_id: str
    hypothesis_id: str
    dataset_and_range: Dict[str, Any]
    instrument: str
    timeframe: str
    strategy_version: str
    parameters: Dict[str, Any]
    assumptions: List[str]
    costs_and_slippage: Dict[str, Any]
    metrics: Dict[str, Any]
    benchmark_comparison: Dict[str, Any]
    walk_forward_evaluation: Dict[str, Any]
    parameter_sensitivity: Dict[str, Any]
    position_sizing_preview: Dict[str, Any]
    evidence_record: AgentEvidenceContract


class HypothesisTestingLoopOutput(BaseModel):
    """Section 5.3: Evaluated hypotheses, simulation evidence, refinement history."""
    model_config = ConfigDict(extra="forbid")

    instrument: str
    timeframe: str
    iterations_executed: int
    termination_reason: str
    final_hypothesis: HypothesisContract
    all_tested_hypotheses: List[HypothesisContract] = Field(default_factory=list)
    simulation_results: List[SimulationResultContract] = Field(default_factory=list)
    overfitting_and_sensitivity_concerns: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    evidence_records: List[AgentEvidenceContract] = Field(default_factory=list)


class ThesisChallengeItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    finding: str
    severity: str  # LOW, MEDIUM, HIGH, CRITICAL


class OpposingViewpointContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    perspective: str  # BULLISH, BEARISH, NEUTRAL
    interpretation: str
    supporting_points: List[str] = Field(default_factory=list)
    trigger_or_confirmation: str


class RiskPanelContract(BaseModel):
    """Section 6: Devil's Advocate & Risk Panel output."""
    model_config = ConfigDict(extra="forbid")

    review_id: str
    instrument: str
    timeframe: str
    main_thesis: str
    strongest_counter_thesis: str
    risk_analysis: Dict[str, Any]
    critical_challenges: List[ThesisChallengeItem] = Field(default_factory=list)
    opposing_viewpoints: List[OpposingViewpointContract] = Field(default_factory=list)
    supporting_evidence: List[str] = Field(default_factory=list)
    contradicting_evidence: List[str] = Field(default_factory=list)
    key_risks: List[str] = Field(default_factory=list)
    invalidation_conditions: List[str] = Field(default_factory=list)
    unresolved_questions: List[str] = Field(default_factory=list)
    risk_status: RiskPanelStatus
    human_review_required: bool = True
    evidence_record: AgentEvidenceContract


class HorizonInsightContract(BaseModel):
    """Section 7.2: Structured insight across Operating/Current, Future, and Action-Oriented horizons."""
    model_config = ConfigDict(extra="forbid")

    horizon: InsightHorizon
    title: str
    summary: str
    details: List[str] = Field(default_factory=list)
    triggers: List[str] = Field(default_factory=list)
    invalidations: List[str] = Field(default_factory=list)
    evidential_status: EvidentialStatus
    supporting_evidence_ids: List[str] = Field(default_factory=list)


class SynthesisContract(BaseModel):
    """Section 12 & Section 7.3: Knowledge Synthesis Engine consolidated output."""
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    synthesis_id: str
    run_id: str
    instrument: str
    timeframe: str
    as_of: datetime
    executive_summary: str
    current_situation: Dict[str, Any]
    news_and_filings: List[Dict[str, Any]]
    quantitative_analysis: Dict[str, Any]
    hypotheses_and_simulations: List[Dict[str, Any]]
    bullish_case: Dict[str, Any]
    bearish_case: Dict[str, Any]
    neutral_case: Dict[str, Any]
    risk_panel: Dict[str, Any]
    opposing_viewpoints: List[Dict[str, Any]]
    insights: List[HorizonInsightContract]
    evidential_breakdown: Dict[str, List[str]]
    possible_actions: List[Dict[str, Any]]
    reassessment_conditions: List[str]
    invalidation_conditions: List[str]
    evidence_ids: List[str]
    evidence_links: List[Dict[str, Any]]
    data_quality_warnings: List[str]
    data_quality: DataQualityStatus
    human_review_required: bool = True


class StagedTradeContract(BaseModel):
    """Section 8.2: Live Trades Staging contract."""
    model_config = ConfigDict(extra="forbid")

    staged_trade_id: str
    synthesis_id: Optional[str] = None
    portfolio_id: str
    proposal_id: Optional[str] = None
    instrument: str
    exchange: str
    side: str
    order_type: str
    quantity: int
    proposed_price: float
    entry_zone: Optional[Dict[str, float]] = None
    stop_loss: float
    targets: List[float] = Field(default_factory=list)
    rationale: str
    supporting_evidence_ids: List[str] = Field(default_factory=list)
    risk_checks: Dict[str, Any]
    data_freshness: str
    expires_at: datetime
    approval_status: str


class DecisionMemoContract(BaseModel):
    """Section 8.3: Persistent, readable Final Decision Memo."""
    model_config = ConfigDict(extra="forbid")

    memo_id: str
    trace_id: str
    run_id: str
    synthesis_id: str
    staged_trade_id: Optional[str] = None
    previous_memo_id: Optional[str] = None
    instrument: str
    exchange: str
    timeframe: str
    status: DecisionMemoStatus
    market_situation_summary: str
    evidence_considered: List[Dict[str, Any]]
    hypothesis_and_simulation: List[Dict[str, Any]]
    risk_panel_challenge: Dict[str, Any]
    opposing_viewpoints: List[Dict[str, Any]]
    proposed_action: Optional[Dict[str, Any]] = None
    entry_zone: Optional[Dict[str, float]] = None
    stop_loss: Optional[float] = None
    targets: List[float] = Field(default_factory=list)
    invalidation_conditions: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    changes_since_previous_memo: List[str] = Field(default_factory=list)
    human_approval_status: str
    markdown_memo: str
    created_at: datetime


class IntegratedDashboardContract(BaseModel):
    """Section 8.1: Consolidated Integrated Dashboard View."""
    model_config = ConfigDict(extra="forbid")

    as_of: datetime
    operating_mode: str
    kill_switch_active: bool
    market_status: Dict[str, Any]
    monitored_instruments: List[Dict[str, Any]]
    news_and_filings: List[Dict[str, Any]]
    quants_tech_findings: Optional[Dict[str, Any]] = None
    hypothesis_testing: Optional[Dict[str, Any]] = None
    risk_panel_conclusions: Optional[Dict[str, Any]] = None
    synthesized_insights: List[Dict[str, Any]] = Field(default_factory=list)
    latest_decision_memo: Optional[Dict[str, Any]] = None
    current_alerts: List[Dict[str, Any]] = Field(default_factory=list)
    live_trades_staging: List[Dict[str, Any]] = Field(default_factory=list)
    data_freshness_and_provider_health: Dict[str, Any]


class PipelineRunRequest(BaseModel):
    symbol: str
    exchange: str = "NSE"
    timeframe: str = "15m"
    stage_candidate_trade: bool = True
    max_hypothesis_iterations: Optional[int] = None
