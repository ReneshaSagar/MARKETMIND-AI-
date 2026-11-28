"""
Quantitative Backtesting Performance Metrics
Calculates Sharpe, Sortino, Calmar, Win Rate, Drawdown, Profit Factor, and Expectancy.
"""

from typing import List, Dict, Any
import numpy as np


class PerformanceMetricsCalculator:
    """Computes comprehensive quantitative performance statistics."""

    @classmethod
    def calculate(
        cls,
        equity_curve: List[float],
        trade_returns: List[float],
        initial_capital: float,
        years: float = 1.0,
        risk_free_rate: float = 0.065,  # 6.5% Indian 10Y G-Sec baseline
    ) -> Dict[str, Any]:
        if not equity_curve or initial_capital <= 0:
            return {}

        final_equity = equity_curve[-1]
        total_return_pct = ((final_equity - initial_capital) / initial_capital) * 100.0

        # CAGR
        cagr = ((final_equity / initial_capital) ** (1.0 / max(years, 0.0833)) - 1.0) * 100.0

        # Maximum Drawdown
        peak = equity_curve[0]
        max_dd = 0.0
        for val in equity_curve:
            if val > peak:
                peak = val
            dd = (peak - val) / peak
            if dd > max_dd:
                max_dd = dd
        max_drawdown_pct = max_dd * 100.0

        # Trades metrics
        total_trades = len(trade_returns)
        winning_trades = [r for r in trade_returns if r > 0]
        losing_trades = [r for r in trade_returns if r < 0]

        win_rate = len(winning_trades) / total_trades if total_trades > 0 else 0.0
        gross_profit = sum(winning_trades) if winning_trades else 0.0
        gross_loss = abs(sum(losing_trades)) if losing_trades else 0.0
        profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (99.0 if gross_profit > 0 else 0.0)

        avg_win = np.mean(winning_trades) if winning_trades else 0.0
        avg_loss = abs(np.mean(losing_trades)) if losing_trades else 0.0
        expectancy = (win_rate * avg_win) - ((1.0 - win_rate) * avg_loss)

        # Daily Returns & Sharpe / Sortino
        eq_series = np.array(equity_curve)
        pct_changes = (eq_series[1:] - eq_series[:-1]) / (eq_series[:-1] + 1e-9)

        if len(pct_changes) > 1 and np.std(pct_changes) > 0:
            daily_rf = risk_free_rate / 252.0
            excess_returns = pct_changes - daily_rf
            sharpe = (np.mean(excess_returns) / np.std(pct_changes)) * np.sqrt(252)

            downside_returns = pct_changes[pct_changes < 0]
            downside_std = np.std(downside_returns) if len(downside_returns) > 1 else np.std(pct_changes)
            sortino = (np.mean(excess_returns) / (downside_std + 1e-9)) * np.sqrt(252)
        else:
            sharpe = 0.0
            sortino = 0.0

        return {
            "initial_capital": round(initial_capital, 2),
            "final_equity": round(final_equity, 2),
            "total_return_pct": round(total_return_pct, 2),
            "cagr_pct": round(cagr, 2),
            "max_drawdown_pct": round(max_drawdown_pct, 2),
            "sharpe_ratio": round(float(sharpe), 2),
            "sortino_ratio": round(float(sortino), 2),
            "total_trades": total_trades,
            "winning_trades": len(winning_trades),
            "losing_trades": len(losing_trades),
            "win_rate_pct": round(win_rate * 100.0, 2),
            "profit_factor": round(profit_factor, 2),
            "average_win": round(float(avg_win), 2),
            "average_loss": round(float(avg_loss), 2),
            "expectancy": round(float(expectancy), 2),
        }
