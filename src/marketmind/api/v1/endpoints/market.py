"""
Market Data, Indicators, and Regime Endpoints
"""

from typing import List, Optional
from fastapi import APIRouter, Query, HTTPException
import pandas as pd
from marketmind.services.market_data import market_data_registry
from marketmind.services.quantitative import TechnicalAnalysisEngine, MarketRegimeClassifier
from marketmind.schemas.market import (
    QuoteResponse,
    CandleResponse,
    IndicatorsResponse,
    RegimeResponse,
)

router = APIRouter(prefix="/market", tags=["Market Data & Indicators"])


@router.get("/quote/{symbol}", response_model=QuoteResponse)
async def get_quote(symbol: str, exchange: str = "NSE"):
    """Fetch live / normalized market quote with market depth."""
    quote = await market_data_registry.get_quote(symbol, exchange)
    return QuoteResponse(
        symbol=quote.symbol,
        exchange=quote.exchange,
        last_price=quote.last_price,
        open_price=quote.open_price,
        high_price=quote.high_price,
        low_price=quote.low_price,
        close_price=quote.close_price,
        volume=quote.volume,
        change_pct=quote.change_pct,
        data_status=quote.data_status.value,
        provider=quote.provider,
        quote_timestamp=quote.quote_timestamp,
        market_depth=quote.market_depth,
    )


@router.get("/history/{symbol}", response_model=List[CandleResponse])
async def get_history(
    symbol: str,
    timeframe: str = "15m",
    limit: int = Query(100, ge=10, le=500),
    exchange: str = "NSE",
):
    """Fetch historical OHLCV candles."""
    candles = await market_data_registry.get_historical_candles(
        symbol=symbol, timeframe=timeframe, limit=limit, exchange=exchange
    )
    return [
        CandleResponse(
            symbol=c.symbol,
            exchange=c.exchange,
            timeframe=c.timeframe,
            open=c.open,
            high=c.high,
            low=c.low,
            close=c.close,
            volume=c.volume,
            timestamp=c.timestamp,
        )
        for c in candles
    ]


@router.get("/indicators/{symbol}", response_model=IndicatorsResponse)
async def get_indicators(symbol: str, timeframe: str = "15m"):
    """Calculate deterministic quantitative technical indicators."""
    candles = await market_data_registry.get_historical_candles(symbol, timeframe=timeframe, limit=100)
    df = pd.DataFrame([{
        "open": c.open, "high": c.high, "low": c.low, "close": c.close, "volume": c.volume
    } for c in candles])

    analysis = TechnicalAnalysisEngine.analyze(df, timeframe=timeframe)
    if "error" in analysis:
        raise HTTPException(status_code=400, detail=analysis["error"])

    return IndicatorsResponse(
        symbol=symbol.upper(),
        timeframe=timeframe,
        metrics=analysis["symbol_metrics"],
        pivots=analysis["pivots"],
        fibonacci=analysis["fibonacci"],
        candlestick_patterns=analysis["candlestick_patterns"],
        bullish_evidence=analysis["bullish_evidence"],
        bearish_evidence=analysis["bearish_evidence"],
        conflicting_signals=analysis["conflicting_signals"],
        data_quality=analysis["data_quality"],
    )


@router.get("/regime", response_model=RegimeResponse)
async def get_regime(symbol: str = "NIFTY 50", timeframe: str = "15m"):
    """Classify the current market regime for a benchmark index or stock."""
    candles = await market_data_registry.get_historical_candles(symbol, timeframe=timeframe, limit=100)
    df = pd.DataFrame([{
        "open": c.open, "high": c.high, "low": c.low, "close": c.close, "volume": c.volume
    } for c in candles])

    regime = MarketRegimeClassifier.classify(df, timeframe=timeframe)
    return RegimeResponse(
        regime=regime["regime"],
        confidence=regime["confidence"],
        trend_strength=regime["trend_strength"],
        volatility_state=regime["volatility_state"],
        evidence=regime["evidence"],
        suitable_strategies=regime["suitable_strategies"],
        unsuitable_strategies=regime["unsuitable_strategies"],
    )


@router.get("/indices")
async def get_indices():
    """Get key benchmark indices (NIFTY 50, NIFTY BANK)."""
    indices = await market_data_registry.get_indices()
    return [i.model_dump(mode="json") for i in indices]


@router.get("/sectors")
async def get_sectors():
    """Get active sector performance summary."""
    return [
        {"sector": "BANKING", "change_pct": 0.65, "strength": "OUTPERFORMING"},
        {"sector": "IT", "change_pct": -0.25, "strength": "CONSOLIDATING"},
        {"sector": "ENERGY", "change_pct": 0.85, "strength": "OUTPERFORMING"},
        {"sector": "AUTO", "change_pct": 0.15, "strength": "NEUTRAL"},
        {"sector": "PHARMA", "change_pct": -0.40, "strength": "UNDERPERFORMING"},
    ]


@router.get("/watchlist")
async def get_watchlist():
    """Get pre-configured primary Indian equity watchlist."""
    return [
        {"symbol": "RELIANCE", "exchange": "NSE", "sector": "Energy"},
        {"symbol": "TCS", "exchange": "NSE", "sector": "IT"},
        {"symbol": "INFY", "exchange": "NSE", "sector": "IT"},
        {"symbol": "HDFCBANK", "exchange": "NSE", "sector": "Banking"},
        {"symbol": "ICICIBANK", "exchange": "NSE", "sector": "Banking"},
        {"symbol": "SBIN", "exchange": "NSE", "sector": "Banking"},
        {"symbol": "LT", "exchange": "NSE", "sector": "Infrastructure"},
        {"symbol": "BHARTIARTL", "exchange": "NSE", "sector": "Telecom"},
    ]
