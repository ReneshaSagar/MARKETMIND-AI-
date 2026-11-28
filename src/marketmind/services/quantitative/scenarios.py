"""
Extensible Scenario-Based Intelligence Engine
Detects market patterns and conditions to initiate contextual reasoning.
"""

from typing import Dict, List, Any, Optional
import pandas as pd
from marketmind.services.quantitative.indicators import TechnicalAnalysisEngine


class ScenarioEngine:
    """
    Evaluates market data against predefined quantitative scenarios.
    These scenarios do not issue blind BUY/SELL commands; they generate structured hypotheses.
    """

    @classmethod
    def evaluate_scenarios(
        cls, df: pd.DataFrame, current_holding: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Evaluate all defined scenarios against current market bar data."""
        metrics = TechnicalAnalysisEngine.analyze(df)
        if "error" in metrics:
            return []

        m = metrics["symbol_metrics"]
        pivots = metrics["pivots"]
        patterns = metrics["candlestick_patterns"]

        last_price = m["last_price"]
        rsi = m["rsi_14"]
        macd = m["macd"]
        macd_sig = m["macd_signal"]
        rvol = m["relative_volume"]
        bb_upper = m["bb_upper"]
        bb_lower = m["bb_lower"]
        ema_20 = m["ema_20"]
        ema_50 = m["ema_50"]
        ema_200 = m["ema_200"]

        triggered_scenarios = []

        # Scenario 1: Price Approaching Major Support (S1 or 200 EMA)
        support_level = pivots["s1"]
        if abs(last_price - support_level) / last_price < 0.007 or abs(last_price - ema_200) / last_price < 0.007:
            key_level = support_level if abs(last_price - support_level) < abs(last_price - ema_200) else ema_200
            triggered_scenarios.append({
                "scenario_id": "PRICE_APPROACHING_SUPPORT",
                "title": f"Price Approaching Key Support Zone ({key_level:.2f})",
                "trigger_condition": f"Price ({last_price:.2f}) is within 0.7% of structural support ({key_level:.2f})",
                "supporting_evidence": [
                    f"Structural pivot/EMA support identified at {key_level:.2f}",
                    f"Current RSI: {rsi:.1f}"
                ],
                "contradictory_evidence": [
                    "If selling volume expands drastically, support may fail (breakdown risk)"
                ],
                "potential_actions": ["MONITOR_BOUNCE", "EVALUATE_RSI_DIVERGENCE", "WAIT_FOR_CONFIRMATION_CANDLE"],
                "risk_assessment": "Moderate risk. If key support breaks on high volume, immediate exit is mandatory.",
                "invalidation_condition": f"Daily close below {key_level * 0.99:.2f} invalidates support thesis.",
                "human_approval_required": True,
            })

        # Scenario 2: Price Approaching Major Resistance (R1 or 52-week/swing high)
        res_level = pivots["r1"]
        if abs(last_price - res_level) / last_price < 0.007:
            triggered_scenarios.append({
                "scenario_id": "PRICE_APPROACHING_RESISTANCE",
                "title": f"Price Approaching Major Overhead Resistance ({res_level:.2f})",
                "trigger_condition": f"Price ({last_price:.2f}) is within 0.7% of resistance ({res_level:.2f})",
                "supporting_evidence": [f"Prior swing / pivot resistance at {res_level:.2f}"],
                "contradictory_evidence": ["Heavy institutional buying volume could cause a breakout"],
                "potential_actions": ["CONSIDER_PARTIAL_PROFIT_BOOKING", "AVOID_NEW_LONG_ENTRY", "WATCH_FOR_REJECTION"],
                "risk_assessment": "Unfavorable risk/reward for fresh long positions right below resistance.",
                "invalidation_condition": f"High volume breakout candle closing above {res_level * 1.005:.2f}.",
                "human_approval_required": True,
            })

        # Scenario 3: Bullish Breakout with Volume Expansion
        if last_price > bb_upper and rvol >= 2.0:
            triggered_scenarios.append({
                "scenario_id": "BULLISH_VOLUME_BREAKOUT",
                "title": "Bullish Volatility Breakout with Heavy Volume Confirmation",
                "trigger_condition": f"Price pierced upper Bollinger Band with Relative Volume {rvol:.2f}x",
                "supporting_evidence": [
                    f"Relative volume {rvol:.2f} confirms strong institutional participation",
                    "Volatility expansion through Bollinger Band upper threshold"
                ],
                "contradictory_evidence": [
                    "Risk of false breakout / bull trap if broad index is weak"
                ],
                "potential_actions": ["IDENTIFY_RETEST_ENTRY", "EVALUATE_MOMENTUM_CONTINUATION"],
                "risk_assessment": "High momentum, higher volatility. Slippage must be accounted for.",
                "invalidation_condition": f"Price drops back below breakout level ({bb_upper:.2f}).",
                "human_approval_required": True,
            })

        # Scenario 4: RSI Oversold Condition
        if rsi < 30:
            triggered_scenarios.append({
                "scenario_id": "RSI_OVERSOLD",
                "title": f"RSI In Deep Oversold Zone ({rsi:.1f})",
                "trigger_condition": f"14-period RSI is at {rsi:.1f} (below standard 30 threshold)",
                "supporting_evidence": ["Market is mathematically stretched to the downside"],
                "contradictory_evidence": [
                    "RSI can remain oversold indefinitely during severe downtrends or structural insolvency"
                ],
                "potential_actions": ["DO_NOT_BLINDLY_BUY", "CHECK_NEWS_CATALYST", "WAIT_FOR_BULLISH_DIVERGENCE"],
                "risk_assessment": "Catching falling knives has ruined more traders than any other pattern.",
                "invalidation_condition": "Continued heavy volume selling invalidates any rebound hypothesis.",
                "human_approval_required": True,
            })

        # Scenario 5: RSI Overbought Condition
        if rsi > 70:
            triggered_scenarios.append({
                "scenario_id": "RSI_OVERBOUGHT",
                "title": f"RSI In Extended Overbought Zone ({rsi:.1f})",
                "trigger_condition": f"14-period RSI is at {rsi:.1f} (above 70 threshold)",
                "supporting_evidence": ["Short-term buying euphoria may be exhausting"],
                "contradictory_evidence": ["Strong trends can push RSI above 75 for weeks"],
                "potential_actions": ["TIGHTEN_TRAILING_STOP", "AVOID_FOMO_ENTRY", "WATCH_FOR_EXHAUSTION_CANDLE"],
                "risk_assessment": "Do not short solely because RSI is > 70 in a strong bull market.",
                "invalidation_condition": "Price continues advancing with high institutional breadth.",
                "human_approval_required": True,
            })

        # Scenario 6: MACD Bullish Crossover
        if len(df) >= 2:
            prev_macd = TechnicalAnalysisEngine.calculate_macd(df["close"].iloc[:-1])[0].iloc[-1]
            prev_sig = TechnicalAnalysisEngine.calculate_macd(df["close"].iloc[:-1])[1].iloc[-1]
            if prev_macd <= prev_sig and macd > macd_sig:
                triggered_scenarios.append({
                    "scenario_id": "MACD_BULLISH_CROSSOVER",
                    "title": "MACD Line Crossed Above Signal Line",
                    "trigger_condition": "MACD crossed above signal line indicating shifting momentum",
                    "supporting_evidence": [f"MACD line ({macd:.4f}) crossed signal ({macd_sig:.4f})"],
                    "contradictory_evidence": ["May produce whipsaws in sideways/choppy market regimes"],
                    "potential_actions": ["CHECK_MARKET_REGIME", "CONFIRM_WITH_PRICE_ACTION"],
                    "risk_assessment": "Reliable only when aligned with broader trend direction.",
                    "invalidation_condition": "MACD immediately recrosses below signal line.",
                    "human_approval_required": True,
                })

        # Scenario 7: Unusual Volume Anomaly (Volume spike without price progress)
        if rvol > 3.0 and abs(df["close"].iloc[-1] - df["open"].iloc[-1]) / (df["high"].iloc[-1] - df["low"].iloc[-1] + 1e-9) < 0.2:
            triggered_scenarios.append({
                "scenario_id": "VOLUME_ABSORPTION_CHURN",
                "title": "Unusual Volume Spike with Narrow Price Body (Absorption/Churn)",
                "trigger_condition": f"Extreme relative volume ({rvol:.2f}x) with compressed candle body",
                "supporting_evidence": ["Massive order flow battle occurring at current price level"],
                "contradictory_evidence": ["Could be institutional block deal or rebalancing event"],
                "potential_actions": ["INVESTIGATE_BLOCK_DEALS", "WAIT_FOR_BREAKOUT_DIRECTION"],
                "risk_assessment": "High probability of imminent sharp expansion once absorption resolves.",
                "invalidation_condition": "Volume returns to normal without directional breakout.",
                "human_approval_required": True,
            })

        # Scenario 8: Holding Stop-Loss or Target Proximity
        if current_holding:
            entry_price = float(current_holding.get("average_entry_price", 0))
            stop_loss = float(current_holding.get("stop_loss_price", 0))
            target = float(current_holding.get("target_price", 0))

            if stop_loss > 0 and last_price <= stop_loss * 1.01:
                triggered_scenarios.append({
                    "scenario_id": "STOP_LOSS_CRITICAL_PROXIMITY",
                    "title": f"Position Approaching Planned Stop-Loss ({stop_loss:.2f})",
                    "trigger_condition": f"Price ({last_price:.2f}) is within 1% of protective stop ({stop_loss:.2f})",
                    "supporting_evidence": ["Predefined risk limit boundary reached"],
                    "contradictory_evidence": ["Temporary wick/spike may trigger slippage"],
                    "potential_actions": ["PREPARE_EXIT", "ENFORCE_DISCIPLINE", "DO_NOT_WIDEN_STOP"],
                    "risk_assessment": "CRITICAL: Widening stops to avoid paper losses is strictly forbidden.",
                    "invalidation_condition": "None. Capital preservation rules are non-negotiable.",
                    "human_approval_required": True,
                })

            if target > 0 and last_price >= target * 0.99:
                triggered_scenarios.append({
                    "scenario_id": "TARGET_PROFIT_REACHED",
                    "title": f"Position Reached Planned Profit Target ({target:.2f})",
                    "trigger_condition": f"Price ({last_price:.2f}) achieved the defined target zone ({target:.2f})",
                    "supporting_evidence": ["Risk/Reward objective successfully met"],
                    "contradictory_evidence": ["Trend may continue further"],
                    "potential_actions": ["BOOK_PROFIT", "TRAIL_STOP_TO_ENTRY", "PARTIAL_EXIT"],
                    "risk_assessment": "Locking in gains protects portfolio from sudden mean-reversion.",
                    "invalidation_condition": "None.",
                    "human_approval_required": True,
                })

        return triggered_scenarios
