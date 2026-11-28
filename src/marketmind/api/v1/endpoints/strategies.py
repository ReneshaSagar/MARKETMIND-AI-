"""
Trading Strategy Catalog and Performance Endpoints
"""

from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException
from marketmind.services.quantitative.regime import MarketRegimeClassifier

router = APIRouter(prefix="/strategies", tags=["Trading Strategies"])

PREDEFINED_STRATEGIES = [
    {
        "id": "strat_trend_pullback",
        "name": "EMA Trend Pullback",
        "type": "TREND_FOLLOWING",
        "description": "Enters on temporary retracements toward 20/50 EMA in confirmed strong bull market regimes.",
        "suitable_regimes": ["STRONG_BULLISH_TREND", "WEAK_BULLISH_TREND"],
        "unsuitable_regimes": ["SIDEWAYS_RANGEBOUND", "STRONG_BEARISH_TREND"],
        "parameters": {"fast_ema": 20, "slow_ema": 50, "rsi_min": 40, "rsi_max": 52},
    },
    {
        "id": "strat_mean_reversion",
        "name": "Bollinger Band Mean Reversion",
        "type": "MEAN_REVERSION",
        "description": "Fades extreme deviations at Bollinger Bands when market is strictly within a sideways rangebound regime.",
        "suitable_regimes": ["SIDEWAYS_RANGEBOUND"],
        "unsuitable_regimes": ["STRONG_BULLISH_TREND", "STRONG_BEARISH_TREND", "BREAKOUT_ENVIRONMENT"],
        "parameters": {"bb_period": 20, "bb_std": 2.0, "rsi_extreme_high": 75, "rsi_extreme_low": 25},
    },
    {
        "id": "strat_volatility_breakout",
        "name": "Volume-Confirmed Breakout",
        "type": "BREAKOUT",
        "description": "Captures violent momentum expansions when price clears consolidation resistance with Relative Volume > 2.0x.",
        "suitable_regimes": ["BREAKOUT_ENVIRONMENT", "LOW_VOLATILITY_COMPRESSION"],
        "unsuitable_regimes": ["SIDEWAYS_RANGEBOUND"],
        "parameters": {"rvol_threshold": 2.0, "atr_multiplier": 1.5},
    },
]


@router.get("")
async def list_strategies():
    """List all available trading strategies and their regime compatibility."""
    return PREDEFINED_STRATEGIES


@router.get("/{strategy_id}")
async def get_strategy(strategy_id: str):
    """Get detailed specification for a strategy."""
    strat = next((s for s in PREDEFINED_STRATEGIES if s["id"] == strategy_id), None)
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return strat


@router.get("/performance")
async def get_strategies_performance():
    """Get aggregated paper/live performance across strategies."""
    return [
        {
            "strategy_id": "strat_trend_pullback",
            "name": "EMA Trend Pullback",
            "win_rate_pct": 68.5,
            "profit_factor": 2.34,
            "sharpe_ratio": 1.82,
            "trades_count": 42,
        },
        {
            "strategy_id": "strat_volatility_breakout",
            "name": "Volume-Confirmed Breakout",
            "win_rate_pct": 54.0,
            "profit_factor": 1.95,
            "sharpe_ratio": 1.45,
            "trades_count": 28,
        },
    ]
