"""
Market Data & Quantitative Schemas
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel


class QuoteResponse(BaseModel):
    symbol: str
    exchange: str
    last_price: float
    open_price: float
    high_price: float
    low_price: float
    close_price: float
    volume: int
    change_pct: float
    data_status: str
    provider: str
    quote_timestamp: datetime
    market_depth: Optional[Dict[str, Any]] = None


class CandleResponse(BaseModel):
    symbol: str
    exchange: str
    timeframe: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    timestamp: datetime


class IndicatorsResponse(BaseModel):
    symbol: str
    timeframe: str
    metrics: Dict[str, Any]
    pivots: Dict[str, float]
    fibonacci: Dict[str, float]
    candlestick_patterns: List[Dict[str, Any]]
    bullish_evidence: List[str]
    bearish_evidence: List[str]
    conflicting_signals: List[str]
    data_quality: str


class RegimeResponse(BaseModel):
    regime: str
    confidence: float
    trend_strength: float
    volatility_state: str
    evidence: List[str]
    suitable_strategies: List[str]
    unsuitable_strategies: List[str]
