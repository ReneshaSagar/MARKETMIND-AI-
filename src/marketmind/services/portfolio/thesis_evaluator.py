"""
Position Thesis Evaluator
Continuously evaluates whether open positions still hold valid mathematical, fundamental, and technical justification.
"""

from typing import Dict, Any, List, Optional


class PositionThesisEvaluator:
    """
    Evaluates open positions against current technical regime, news catalysts, and stop/target boundaries.
    """

    @classmethod
    def evaluate_position(
        cls,
        holding: Dict[str, Any],
        current_price: float,
        current_regime: str,
        relevant_news: List[Dict[str, Any]],
        technical_metrics: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Evaluate an open holding to produce a clear Next Best Action (HOLD, TRIM, EXIT, TRAIL_STOP).
        """
        symbol = holding["symbol"]
        entry_price = float(holding.get("average_entry_price", current_price))
        stop_loss = float(holding.get("stop_loss", 0.0))
        target = float(holding.get("target", 0.0))
        unrealized_pnl_pct = float(holding.get("unrealized_pnl_pct", 0.0))
        
        reasons: List[str] = []
        invalidation_flags: List[str] = []
        action = "HOLD"

        # 1. Stop Loss Enforcment
        if stop_loss > 0 and current_price <= stop_loss:
            action = "EXIT_STOP_LOSS"
            reasons.append(f"Price ({current_price:.2f}) has hit or breached defined stop loss ({stop_loss:.2f}). Capital protection mandatory.")
            invalidation_flags.append("Stop loss violated.")

        # 2. Target Profit Reached
        elif target > 0 and current_price >= target:
            action = "BOOK_PROFIT"
            reasons.append(f"Price ({current_price:.2f}) reached or exceeded target objective ({target:.2f}).")
            reasons.append("Consider closing 50-100% of position and trailing remainder.")

        # 3. Market Regime Change Discrepancy
        elif "BEARISH" in current_regime and unrealized_pnl_pct < 0:
            action = "TRIM_OR_EXIT"
            reasons.append(f"Market regime transitioned to {current_regime} while position is negative ({unrealized_pnl_pct:.2f}%).")
            reasons.append("Holding a losing position into a confirmed bearish regime violates risk preservation rules.")
            invalidation_flags.append("Regime no longer supports bullish continuation thesis.")

        # 4. Severe Negative News Catalyst
        high_severity_neg_news = [
            n for n in relevant_news if n.get("severity") in ["HIGH", "CRITICAL"] and "miss" in n.get("headline", "").lower()
        ]
        if high_severity_neg_news:
            action = "HUMAN_REVIEW_REQUIRED"
            reasons.append(f"High-severity negative news detected: '{high_severity_neg_news[0].get('headline')}'.")
            reasons.append("Fundamental assumptions may be compromised.")

        # 5. Thesis Still Intact
        if not reasons:
            action = "HOLD"
            reasons.append(f"Original investment thesis remains valid. Current price ({current_price:.2f}) operates comfortably within stop/target boundaries.")
            reasons.append(f"Market regime ({current_regime}) continues to support the structure.")

        return {
            "symbol": symbol,
            "recommended_action": action,
            "is_thesis_valid": len(invalidation_flags) == 0,
            "reasons": reasons,
            "invalidation_flags": invalidation_flags,
            "current_price": current_price,
            "stop_loss": stop_loss,
            "target": target,
            "unrealized_pnl_pct": unrealized_pnl_pct,
            "regime": current_regime,
        }
