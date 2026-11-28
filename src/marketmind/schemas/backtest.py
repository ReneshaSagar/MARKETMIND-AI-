"""
Backtest Request and Performance Schemas
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel


class BacktestRunRequest(BaseModel):
    symbol: str
    strategy_name: str = "TREND_MOMENTUM_PULLBACK"
    timeframe: str = "15m"
    initial_capital: float = 100000.0
    risk_per_trade_pct: float = 1.0
    stop_loss_pct: float = 1.5
    target_pct: float = 3.5


class BacktestMetrics(BaseModel):
    initial_capital: float
    final_equity: float
    total_return_pct: float
    cagr_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float
    sortino_ratio: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate_pct: float
    profit_factor: float
    average_win: float
    average_loss: float
    expectancy: float


class BacktestRunResponse(BaseModel):
    strategy_name: str
    symbol: str
    metrics: BacktestMetrics
    equity_curve: List[float]
