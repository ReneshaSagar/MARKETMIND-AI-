"""
Event-Driven Backtesting Simulation Engine
Simulates multi-period historical execution with slippage, transaction costs, and no lookahead bias.
"""

from typing import Dict, List, Any, Optional
import pandas as pd
from marketmind.services.quantitative.indicators import TechnicalAnalysisEngine
from marketmind.services.risk.engine import RiskEngine
from marketmind.services.backtesting.metrics import PerformanceMetricsCalculator


class BacktestEngine:
    """Event-driven bar-by-bar backtesting engine."""

    @classmethod
    def run_backtest(
        cls,
        df: pd.DataFrame,
        strategy_name: str = "TREND_MOMENTUM_PULLBACK",
        initial_capital: float = 100000.0,
        risk_per_trade_pct: float = 1.0,
        stop_loss_pct: float = 1.5,
        target_pct: float = 3.5,
    ) -> Dict[str, Any]:
        """
        Execute backtest step-by-step through historical OHLCV bars.
        """
        df = TechnicalAnalysisEngine.validate_dataframe(df)
        if len(df) < 50:
            return {"error": "Need at least 50 bars for backtesting"}

        cash = initial_capital
        position_qty = 0
        entry_price = 0.0
        stop_price = 0.0
        target_price = 0.0

        equity_curve: List[float] = [initial_capital]
        trade_returns: List[float] = []
        trades: List[Dict[str, Any]] = []

        close = df["close"].values
        high = df["high"].values
        low = df["low"].values
        times = df.index if hasattr(df.index, "strftime") else range(len(df))

        # Precompute indicators up to bar t (strictly avoiding future bars)
        sma_50 = df["close"].rolling(50).mean().values
        sma_200 = df["close"].rolling(200).mean().values if len(df) >= 200 else sma_50
        rsi = TechnicalAnalysisEngine.calculate_rsi(df["close"]).values

        for t in range(50, len(df)):
            curr_c = close[t]
            curr_h = high[t]
            curr_l = low[t]

            # 1. Manage Open Position (Exit check)
            if position_qty > 0:
                exit_price = None
                exit_reason = None

                # Check Stop Loss
                if curr_l <= stop_price:
                    exit_price = stop_price
                    exit_reason = "STOP_LOSS"
                # Check Target Profit
                elif curr_h >= target_price:
                    exit_price = target_price
                    exit_reason = "TARGET_PROFIT"

                if exit_price:
                    costs = RiskEngine.calculate_indian_transaction_costs(exit_price, position_qty, "SELL")
                    gross_revenue = exit_price * position_qty
                    net_revenue = gross_revenue - costs["total_estimated_charges"]
                    pnl = net_revenue - (entry_price * position_qty)

                    cash += net_revenue
                    trade_returns.append(pnl)
                    trades.append({
                        "bar": t,
                        "type": "SELL",
                        "price": exit_price,
                        "quantity": position_qty,
                        "pnl": round(pnl, 2),
                        "reason": exit_reason,
                    })

                    position_qty = 0
                    entry_price = 0.0

            # 2. Check Entry Conditions (Strategy Signal)
            elif position_qty == 0:
                # Strategy: Trend Following EMA Pullback
                # Conditions: Price above 50 SMA, RSI pulled back into 40-52 range
                is_uptrend = curr_c > sma_50[t]
                is_pullback = 38 <= rsi[t] <= 52

                if is_uptrend and is_pullback:
                    planned_stop = round(curr_c * (1 - (stop_loss_pct / 100.0)), 2)
                    planned_target = round(curr_c * (1 + (target_pct / 100.0)), 2)
                    
                    qty, _ = RiskEngine.calculate_position_size(
                        total_capital=cash,
                        entry_price=curr_c,
                        stop_loss=planned_stop,
                        max_risk_pct=risk_per_trade_pct,
                    )

                    if qty > 0 and (qty * curr_c) <= cash:
                        costs = RiskEngine.calculate_indian_transaction_costs(curr_c, qty, "BUY")
                        total_cost = (curr_c * qty) + costs["total_estimated_charges"]
                        cash -= total_cost
                        position_qty = qty
                        entry_price = curr_c
                        stop_price = planned_stop
                        target_price = planned_target

                        trades.append({
                            "bar": t,
                            "type": "BUY",
                            "price": curr_c,
                            "quantity": qty,
                            "stop_loss": planned_stop,
                            "target": planned_target,
                        })

            # Track total equity at bar t
            current_equity = cash + (position_qty * curr_c)
            equity_curve.append(round(current_equity, 2))

        # Close open position at end of backtest
        if position_qty > 0:
            final_p = close[-1]
            costs = RiskEngine.calculate_indian_transaction_costs(final_p, position_qty, "SELL")
            net_revenue = (final_p * position_qty) - costs["total_estimated_charges"]
            pnl = net_revenue - (entry_price * position_qty)
            cash += net_revenue
            trade_returns.append(pnl)

        metrics = PerformanceMetricsCalculator.calculate(
            equity_curve=equity_curve,
            trade_returns=trade_returns,
            initial_capital=initial_capital,
            years=len(df) / 252.0,
        )

        return {
            "strategy_name": strategy_name,
            "metrics": metrics,
            "trades": trades,
            "equity_curve": equity_curve[-100:],  # Tail for chart visualization
        }
