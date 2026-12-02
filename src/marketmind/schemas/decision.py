"""
Agent Decision & Analysis Schemas
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel


class AnalyzeRequest(BaseModel):
    symbol: str
    timeframe: str = "15m"


class AskQuestionRequest(BaseModel):
    question: str
    symbol: Optional[str] = None
    agent_type: Optional[str] = None
    timeframe: Optional[str] = "15m"
    history: Optional[List[Dict[str, str]]] = None


class EntryZone(BaseModel):
    low: Optional[float] = None
    high: Optional[float] = None


class DecisionResponse(BaseModel):
    decision_id: str
    run_id: str
    symbol: str
    exchange: str
    decision: str  # BUY_CANDIDATE, SELL_CANDIDATE, HOLD, WAIT, NO_TRADE, HUMAN_REVIEW_REQUIRED
    market_regime: str
    regime_confidence: float
    timeframe: str
    entry_zone: Optional[EntryZone] = None
    stop_loss: Optional[float] = None
    targets: List[float] = []
    risk_reward: Optional[float] = None
    confidence: float
    bullish_evidence: List[str] = []
    bearish_evidence: List[str] = []
    neutral_evidence: List[str] = []
    news_context: List[str] = []
    rag_sources: List[Dict[str, Any]] = []
    invalidation_conditions: List[str] = []
    data_quality: str
    human_approval_required: bool
    reasoning: str
    limitations: List[str] = []
    execution_time_ms: float
