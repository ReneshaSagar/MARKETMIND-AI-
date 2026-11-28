"""
Market Regime Classification Engine
Classifies the market into distinct behavioral states using multi-indicator evidence.
"""

from typing import Dict, Any, List
import pandas as pd
from marketmind.services.quantitative.indicators import TechnicalAnalysisEngine


class MarketRegimeClassifier:
    """
    Deterministic Market Regime Classifier.
    Evaluates Trend, Volatility, Momentum, and Volume to select the optimal market regime.
    """

    REGIMES = [
        "STRONG_BULLISH_TREND",
        "WEAK_BULLISH_TREND",
        "STRONG_BEARISH_TREND",
        "WEAK_BEARISH_TREND",
        "SIDEWAYS_RANGEBOUND",
        "HIGH_VOLATILITY_EXPANSION",
        "LOW_VOLATILITY_COMPRESSION",
        "BREAKOUT_ENVIRONMENT",
        "MEAN_REVERTING_ENVIRONMENT",
        "UNCERTAIN_TRANSITION",
    ]

    @classmethod
    def classify(cls, df: pd.DataFrame, timeframe: str = "15m") -> Dict[str, Any]:
        """
        Classify market regime from OHLCV data.
        Returns regime type, confidence score, evidence dictionary, and strategy compatibility.
        """
        metrics = TechnicalAnalysisEngine.analyze(df, timeframe=timeframe)
        if "error" in metrics:
            return {
                "regime": "UNCERTAIN_TRANSITION",
                "confidence": 0.0,
                "reason": metrics["error"],
                "evidence": {},
                "suitable_strategies": [],
                "unsuitable_strategies": ["ALL"],
            }

        m = metrics["symbol_metrics"]
        last_price = m["last_price"]
        ema_20 = m["ema_20"]
        ema_50 = m["ema_50"]
        ema_200 = m["ema_200"]
        adx = m["adx_14"]
        plus_di = m["plus_di"]
        minus_di = m["minus_di"]
        rsi = m["rsi_14"]
        rvol = m["relative_volume"]
        slope = m["trend_slope_pct"]
        bb_upper = m["bb_upper"]
        bb_lower = m["bb_lower"]

        evidence: List[str] = []
        suitable_strategies: List[str] = []
        unsuitable_strategies: List[str] = []

        # 1. Strong Bullish Trend
        if last_price > ema_20 > ema_50 > ema_200 and adx >= 25 and plus_di > minus_di:
            regime = "STRONG_BULLISH_TREND"
            confidence = min(0.95, 0.65 + (adx / 100.0))
            evidence.append(f"Bullish EMA fan alignment (Price > EMA20 > EMA50 > EMA200)")
            evidence.append(f"ADX at {adx:.1f} indicates strong trend conviction")
            evidence.append(f"+DI ({plus_di:.1f}) dominant over -DI ({minus_di:.1f})")
            suitable_strategies = ["TREND_FOLLOWING", "PULLBACK_BUYING", "MOMENTUM_BREAKOUT"]
            unsuitable_strategies = ["SHORT_SELLING", "CONTRARIAN_FADING", "MEAN_REVERSION_SHORT"]

        # 2. Strong Bearish Trend
        elif last_price < ema_20 < ema_50 < ema_200 and adx >= 25 and minus_di > plus_di:
            regime = "STRONG_BEARISH_TREND"
            confidence = min(0.95, 0.65 + (adx / 100.0))
            evidence.append(f"Bearish EMA fan alignment (Price < EMA20 < EMA50 < EMA200)")
            evidence.append(f"ADX at {adx:.1f} confirms aggressive persistent selling")
            evidence.append(f"-DI ({minus_di:.1f}) dominant over +DI ({plus_di:.1f})")
            suitable_strategies = ["SHORT_MOMENTUM", "SELL_ON_BOUNCE", "HEDGING"]
            unsuitable_strategies = ["BOTTOM_FISHING", "NAIVE_DIP_BUYING", "LONG_BREAKOUTS"]

        # 3. Breakout Environment (high volume + crossing key bands/levels)
        elif rvol >= 2.0 and (last_price > bb_upper or last_price < bb_lower):
            regime = "BREAKOUT_ENVIRONMENT"
            confidence = 0.85
            evidence.append(f"Unusual volume expansion (Relative Volume {rvol:.2f}x)")
            evidence.append("Price piercing Bollinger Bands with aggressive expansion")
            suitable_strategies = ["VOLATILITY_BREAKOUT", "MOMENTUM_EXPANSION"]
            unsuitable_strategies = ["RANGE_BOUND_OSCILLATORS", "GRID_TRADING"]

        # 4. Low Volatility Compression (Squeeze before a breakout)
        elif adx < 18 and abs(bb_upper - bb_lower) / last_price < 0.02:
            regime = "LOW_VOLATILITY_COMPRESSION"
            confidence = 0.80
            evidence.append("Bollinger Bands contracted within 2% band, indicating tight squeeze")
            evidence.append(f"ADX low at {adx:.1f}, indicating absence of directional momentum")
            suitable_strategies = ["WAIT_FOR_BREAKOUT", "OPTION_STRADDLE_PREPARATION"]
            unsuitable_strategies = ["TREND_FOLLOWING", "MOMENTUM"]

        # 5. Sideways / Rangebound Market
        elif adx < 20 and 40 <= rsi <= 60:
            regime = "SIDEWAYS_RANGEBOUND"
            confidence = 0.75
            evidence.append(f"ADX weak at {adx:.1f} (<20) signaling lack of trend")
            evidence.append(f"RSI oscillating between 40-60 ({rsi:.1f})")
            suitable_strategies = ["MEAN_REVERSION", "SUPPORT_RESISTANCE_RANGE_SCALPING"]
            unsuitable_strategies = ["TREND_FOLLOWING", "MOMENTUM_PURSUIT"]

        # 6. Weak Bullish Trend
        elif last_price > ema_50 and slope > 0.05:
            regime = "WEAK_BULLISH_TREND"
            confidence = 0.65
            evidence.append(f"Price above 50 EMA with modest positive slope ({slope:.2f}%)")
            suitable_strategies = ["SELECTIVE_PULLBACK_BUYING", "TIGHT_STOP_SWINGS"]
            unsuitable_strategies = ["AGGRESSIVE_MOMENTUM"]

        # 7. Weak Bearish Trend
        elif last_price < ema_50 and slope < -0.05:
            regime = "WEAK_BEARISH_TREND"
            confidence = 0.65
            evidence.append(f"Price below 50 EMA with negative slope ({slope:.2f}%)")
            suitable_strategies = ["DEFENSIVE_HOLDING", "PROFIT_PROTECTION"]
            unsuitable_strategies = ["AGGRESSIVE_BUYING"]

        # 8. Uncertain / Transition
        else:
            regime = "UNCERTAIN_TRANSITION"
            confidence = 0.50
            evidence.append("Indicators show conflicting directional signals; moving averages converging")
            suitable_strategies = ["WAIT", "NO_TRADE", "CAPITAL_PRESERVATION"]
            unsuitable_strategies = ["ALL_DIRECTIONAL_TRADES"]

        return {
            "regime": regime,
            "confidence": round(confidence, 3),
            "trend_strength": round(adx / 100.0, 3),
            "volatility_state": "EXPANDING" if rvol > 1.5 else "COMPRESSING" if adx < 18 else "NORMAL",
            "evidence": evidence,
            "suitable_strategies": suitable_strategies,
            "unsuitable_strategies": unsuitable_strategies,
            "underlying_metrics": m,
        }
