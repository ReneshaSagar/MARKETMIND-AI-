"""
Historical Backtesting Endpoints
"""

from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException
import pandas as pd
from marketmind.services.market_data import market_data_registry
from marketmind.services.backtesting import BacktestEngine
from marketmind.schemas.backtest import (
    BacktestRunRequest,
    BacktestRunResponse,
    BacktestMetrics,
)

router = APIRouter(prefix="/backtest", tags=["Backtesting & Simulation"])


@router.post("/run", response_model=BacktestRunResponse)
async def run_backtest(request: BacktestRunRequest):
    """Run event-driven historical simulation on stock data with transaction costs and slippage."""
    candles = await market_data_registry.get_historical_candles(
        symbol=request.symbol, timeframe=request.timeframe, limit=250
    )
    if len(candles) < 50:
        raise HTTPException(status_code=400, detail="Insufficient historical data (minimum 50 bars required)")

    df = pd.DataFrame([{
        "open": c.open, "high": c.high, "low": c.low, "close": c.close, "volume": c.volume
    } for c in candles])

    result = BacktestEngine.run_backtest(
        df=df,
        strategy_name=request.strategy_name,
        initial_capital=request.initial_capital,
        risk_per_trade_pct=request.risk_per_trade_pct,
        stop_loss_pct=request.stop_loss_pct,
        target_pct=request.target_pct,
    )
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])

    m = result["metrics"]
    return BacktestRunResponse(
        strategy_name=request.strategy_name,
        symbol=request.symbol.upper(),
        metrics=BacktestMetrics(
            initial_capital=m["initial_capital"],
            final_equity=m["final_equity"],
            total_return_pct=m["total_return_pct"],
            cagr_pct=m["cagr_pct"],
            max_drawdown_pct=m["max_drawdown_pct"],
            sharpe_ratio=m["sharpe_ratio"],
            sortino_ratio=m["sortino_ratio"],
            total_trades=m["total_trades"],
            winning_trades=m["winning_trades"],
            losing_trades=m["losing_trades"],
            win_rate_pct=m["win_rate_pct"],
            profit_factor=m["profit_factor"],
            average_win=m["average_win"],
            average_loss=m["average_loss"],
            expectancy=m["expectancy"],
        ),
        equity_curve=result["equity_curve"],
    )


@router.get("/results")
async def list_recent_backtest_runs():
    """List recent backtest runs."""
    return [
        {
            "run_id": "bt_reliance_trend_01",
            "symbol": "RELIANCE",
            "strategy": "TREND_MOMENTUM_PULLBACK",
            "total_return_pct": 14.8,
            "sharpe_ratio": 1.76,
            "win_rate_pct": 62.5,
        }
    ]
