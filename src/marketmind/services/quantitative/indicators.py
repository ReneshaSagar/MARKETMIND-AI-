"""
Deterministic Quantitative and Technical Analysis Engine
Provides pure mathematical and statistical calculations without LLM dependency.
"""

from typing import Dict, List, Optional, Any, Tuple
import numpy as np
import pandas as pd


class TechnicalAnalysisEngine:
    """
    High-performance, deterministic technical analysis engine for Indian & Global equities.
    Calculates Trend, Momentum, Volatility, Volume, Price Structure, and Candlestick Patterns.
    """

    @staticmethod
    def validate_dataframe(df: pd.DataFrame) -> pd.DataFrame:
        """Validate and prepare OHLCV dataframe."""
        required = ["open", "high", "low", "close", "volume"]
        missing = [col for col in required if col not in df.columns]
        if missing:
            raise ValueError(f"Missing required OHLCV columns: {missing}")
        
        df = df.copy()
        for col in required:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df.dropna(subset=required, inplace=True)
        return df

    # ==========================================
    # 1. TREND INDICATORS
    # ==========================================

    @staticmethod
    def calculate_sma(series: pd.Series, periods: List[int] = [5, 10, 20, 50, 100, 200]) -> Dict[str, pd.Series]:
        results = {}
        for p in periods:
            results[f"sma_{p}"] = series.rolling(window=p).mean()
        return results

    @staticmethod
    def calculate_ema(series: pd.Series, periods: List[int] = [9, 12, 20, 21, 26, 50, 200]) -> Dict[str, pd.Series]:
        results = {}
        for p in periods:
            results[f"ema_{p}"] = series.ewm(span=p, adjust=False).mean()
        return results

    @staticmethod
    def calculate_trend_slope(series: pd.Series, window: int = 10) -> float:
        """Calculate linear regression slope over the last N periods to measure direction and velocity."""
        if len(series) < window:
            return 0.0
        y = series.iloc[-window:].values
        x = np.arange(window)
        # Normalize y by initial price to get percentage slope per bar
        y_norm = (y - y[0]) / (y[0] + 1e-9)
        slope, _ = np.polyfit(x, y_norm, 1)
        return float(slope * 100.0)

    # ==========================================
    # 2. MOMENTUM INDICATORS
    # ==========================================

    @staticmethod
    def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
        """Calculate RSI using Wilder's exponential smoothing method."""
        delta = series.diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)
        
        avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
        
        rs = avg_gain / (avg_loss + 1e-9)
        rsi = 100 - (100 / (1 + rs))
        return rsi

    @staticmethod
    def calculate_macd(
        series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
    ) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """Calculate MACD line, Signal line, and Histogram."""
        ema_fast = series.ewm(span=fast, adjust=False).mean()
        ema_slow = series.ewm(span=slow, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        histogram = macd_line - signal_line
        return macd_line, signal_line, histogram

    @staticmethod
    def calculate_stochastic(
        high: pd.Series, low: pd.Series, close: pd.Series, k_period: int = 14, d_period: int = 3
    ) -> Tuple[pd.Series, pd.Series]:
        """Calculate Fast %K and Slow %D."""
        lowest_low = low.rolling(window=k_period).min()
        highest_high = high.rolling(window=k_period).max()
        k_fast = 100 * ((close - lowest_low) / (highest_high - lowest_low + 1e-9))
        d_slow = k_fast.rolling(window=d_period).mean()
        return k_fast, d_slow

    @staticmethod
    def calculate_adx(
        high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14
    ) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """Calculate Average Directional Index (ADX), +DI, and -DI."""
        tr1 = high - low
        tr2 = (high - close.shift(1)).abs()
        tr3 = (low - close.shift(1)).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.ewm(alpha=1/period, adjust=False).mean()

        up_move = high - high.shift(1)
        down_move = low.shift(1) - low

        plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
        minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

        plus_di = 100 * (pd.Series(plus_dm, index=high.index).ewm(alpha=1/period, adjust=False).mean() / (atr + 1e-9))
        minus_di = 100 * (pd.Series(minus_dm, index=high.index).ewm(alpha=1/period, adjust=False).mean() / (atr + 1e-9))

        dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di + 1e-9))
        adx = dx.ewm(alpha=1/period, adjust=False).mean()
        return adx, plus_di, minus_di

    # ==========================================
    # 3. VOLATILITY INDICATORS
    # ==========================================

    @staticmethod
    def calculate_atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
        """Calculate Average True Range (ATR)."""
        tr1 = high - low
        tr2 = (high - close.shift(1)).abs()
        tr3 = (low - close.shift(1)).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        return tr.ewm(alpha=1/period, adjust=False).mean()

    @staticmethod
    def calculate_bollinger_bands(
        series: pd.Series, period: int = 20, std_dev: float = 2.0
    ) -> Tuple[pd.Series, pd.Series, pd.Series, pd.Series, pd.Series]:
        """Calculate Middle, Upper, Lower, Bandwidth, and %B."""
        sma = series.rolling(window=period).mean()
        rolling_std = series.rolling(window=period).std()
        upper = sma + (rolling_std * std_dev)
        lower = sma - (rolling_std * std_dev)
        bandwidth = (upper - lower) / (sma + 1e-9)
        percent_b = (series - lower) / (upper - lower + 1e-9)
        return sma, upper, lower, bandwidth, percent_b

    @staticmethod
    def calculate_historical_volatility(close: pd.Series, window: int = 20) -> float:
        """Annualized historical volatility based on log returns (252 trading days)."""
        if len(close) < window + 1:
            return 0.0
        log_ret = np.log(close / close.shift(1)).dropna()
        vol = log_ret.iloc[-window:].std() * np.sqrt(252)
        return float(vol)

    # ==========================================
    # 4. VOLUME INDICATORS
    # ==========================================

    @staticmethod
    def calculate_vwap(df: pd.DataFrame) -> pd.Series:
        """Volume-Weighted Average Price (VWAP)."""
        typical_price = (df["high"] + df["low"] + df["close"]) / 3.0
        cum_vol_price = (typical_price * df["volume"]).cumsum()
        cum_vol = df["volume"].cumsum()
        return cum_vol_price / (cum_vol + 1e-9)

    @staticmethod
    def calculate_obv(close: pd.Series, volume: pd.Series) -> pd.Series:
        """On-Balance Volume (OBV)."""
        direction = np.sign(close.diff()).fillna(0)
        return (direction * volume).cumsum()

    @staticmethod
    def calculate_relative_volume(volume: pd.Series, window: int = 20) -> float:
        """Current volume compared to 20-period average volume."""
        if len(volume) < window:
            return 1.0
        avg_vol = volume.iloc[-window:].mean()
        if avg_vol == 0:
            return 1.0
        return float(volume.iloc[-1] / avg_vol)

    # ==========================================
    # 5. PRICE STRUCTURE & FIBONACCI
    # ==========================================

    @staticmethod
    def calculate_pivot_points(high: float, low: float, close: float) -> Dict[str, float]:
        """Standard Pivot Points (P, R1, R2, R3, S1, S2, S3)."""
        pivot = (high + low + close) / 3.0
        r1 = (2 * pivot) - low
        s1 = (2 * pivot) - high
        r2 = pivot + (high - low)
        s2 = pivot - (high - low)
        r3 = high + 2 * (pivot - low)
        s3 = low - 2 * (high - pivot)
        return {
            "pivot": round(pivot, 2),
            "r1": round(r1, 2),
            "r2": round(r2, 2),
            "r3": round(r3, 2),
            "s1": round(s1, 2),
            "s2": round(s2, 2),
            "s3": round(s3, 2),
        }

    @staticmethod
    def calculate_fibonacci_levels(high: float, low: float, trend: str = "UP") -> Dict[str, float]:
        """Fibonacci Retracement and Extension Levels."""
        diff = high - low
        if trend == "UP":
            return {
                "0.0%": round(high, 2),
                "23.6%": round(high - 0.236 * diff, 2),
                "38.2%": round(high - 0.382 * diff, 2),
                "50.0%": round(high - 0.500 * diff, 2),
                "61.8%": round(high - 0.618 * diff, 2),
                "78.6%": round(high - 0.786 * diff, 2),
                "100.0%": round(low, 2),
                "ext_161.8%": round(high + 0.618 * diff, 2),
            }
        else:
            return {
                "0.0%": round(low, 2),
                "23.6%": round(low + 0.236 * diff, 2),
                "38.2%": round(low + 0.382 * diff, 2),
                "50.0%": round(low + 0.500 * diff, 2),
                "61.8%": round(low + 0.618 * diff, 2),
                "78.6%": round(low + 0.786 * diff, 2),
                "100.0%": round(high, 2),
                "ext_161.8%": round(low - 0.618 * diff, 2),
            }

    # ==========================================
    # 6. CANDLESTICK PATTERNS
    # ==========================================

    @staticmethod
    def detect_candlestick_patterns(df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Identify key candlestick patterns with reliability ratings."""
        if len(df) < 3:
            return []

        patterns = []
        c = df["close"].values
        o = df["open"].values
        h = df["high"].values
        l = df["low"].values

        curr_body = abs(c[-1] - o[-1])
        curr_range = h[-1] - l[-1] + 1e-9
        prev_body = abs(c[-2] - o[-2])

        # 1. Doji
        if curr_body / curr_range < 0.1:
            patterns.append({
                "pattern": "DOJI",
                "bias": "NEUTRAL",
                "significance": "MEDIUM",
                "description": "Indicates market indecision and potential equilibrium between buyers and sellers."
            })

        # 2. Hammer & Hanging Man
        lower_shadow = min(o[-1], c[-1]) - l[-1]
        upper_shadow = h[-1] - max(o[-1], c[-1])
        if lower_shadow >= (2 * curr_body) and upper_shadow <= max(0.35 * curr_body, 0.1 * curr_range):
            if c[-1] < c[-2]:  # In downtrend
                patterns.append({
                    "pattern": "HAMMER",
                    "bias": "BULLISH",
                    "significance": "HIGH",
                    "description": "Bullish reversal candidate; sellers rejected strongly at lows."
                })
            else:
                patterns.append({
                    "pattern": "HANGING_MAN",
                    "bias": "BEARISH",
                    "significance": "MEDIUM",
                    "description": "Potential exhaustion of upward momentum with emerging seller pressure."
                })

        # 3. Shooting Star
        if upper_shadow >= (2 * curr_body) and lower_shadow <= max(0.35 * curr_body, 0.1 * curr_range):
            patterns.append({
                "pattern": "SHOOTING_STAR",
                "bias": "BEARISH",
                "significance": "HIGH",
                "description": "Bearish reversal candidate; buyers pushed high but were firmly rejected by close."
            })

        # 4. Bullish Engulfing
        if c[-2] < o[-2] and c[-1] > o[-1] and o[-1] <= c[-2] and c[-1] >= o[-2]:
            patterns.append({
                "pattern": "BULLISH_ENGULFING",
                "bias": "BULLISH",
                "significance": "VERY_HIGH",
                "description": "Strong bullish demand completely overwhelmed prior bar's selling pressure."
            })

        # 5. Bearish Engulfing
        if c[-2] > o[-2] and c[-1] < o[-1] and o[-1] >= c[-2] and c[-1] <= o[-2]:
            patterns.append({
                "pattern": "BEARISH_ENGULFING",
                "bias": "BEARISH",
                "significance": "VERY_HIGH",
                "description": "Strong selling supply completely engulfed prior bar's buying advance."
            })

        # 6. Marubozu
        if curr_body / curr_range > 0.85:
            bias = "BULLISH" if c[-1] > o[-1] else "BEARISH"
            patterns.append({
                "pattern": f"{bias}_MARUBOZU",
                "bias": bias,
                "significance": "HIGH",
                "description": f"Decisive {bias.lower()} conviction with virtually no counter-shadows."
            })

        return patterns

    # ==========================================
    # 7. CONTEXT-AWARE COMPREHENSIVE ANALYSIS
    # ==========================================

    @classmethod
    def analyze(cls, df: pd.DataFrame, timeframe: str = "15m") -> Dict[str, Any]:
        """
        Execute full technical suite on OHLCV data.
        Returns indicator metrics, bullish/bearish/neutral evidence, and conflicting signals.
        """
        df = cls.validate_dataframe(df)
        if len(df) < 50:
            return {
                "error": "Insufficient bars for reliable quantitative analysis (minimum 50 bars required)",
                "data_quality": "INSUFFICIENT_DATA",
                "bar_count": len(df),
            }

        close = df["close"]
        high = df["high"]
        low = df["low"]
        volume = df["volume"]

        last_price = float(close.iloc[-1])
        last_open = float(df["open"].iloc[-1])
        last_high = float(high.iloc[-1])
        last_low = float(low.iloc[-1])
        last_volume = int(volume.iloc[-1])

        # Indicator values
        sma = cls.calculate_sma(close)
        ema = cls.calculate_ema(close)
        rsi = cls.calculate_rsi(close)
        macd, signal, hist = cls.calculate_macd(close)
        stoch_k, stoch_d = cls.calculate_stochastic(high, low, close)
        adx, plus_di, minus_di = cls.calculate_adx(high, low, close)
        atr = cls.calculate_atr(high, low, close)
        bb_sma, bb_upper, bb_lower, bb_width, bb_pct_b = cls.calculate_bollinger_bands(close)
        vwap = cls.calculate_vwap(df)
        rvol = cls.calculate_relative_volume(volume)
        hist_vol = cls.calculate_historical_volatility(close)
        pivots = cls.calculate_pivot_points(high.iloc[-2], low.iloc[-2], close.iloc[-2])
        fibs = cls.calculate_fibonacci_levels(high.max(), low.min())
        patterns = cls.detect_candlestick_patterns(df)
        slope = cls.calculate_trend_slope(close, window=10)

        # Snapshot of current values
        curr_rsi = float(rsi.iloc[-1]) if not pd.isna(rsi.iloc[-1]) else 50.0
        curr_macd = float(macd.iloc[-1]) if not pd.isna(macd.iloc[-1]) else 0.0
        curr_signal = float(signal.iloc[-1]) if not pd.isna(signal.iloc[-1]) else 0.0
        curr_hist = float(hist.iloc[-1]) if not pd.isna(hist.iloc[-1]) else 0.0
        curr_adx = float(adx.iloc[-1]) if not pd.isna(adx.iloc[-1]) else 20.0
        curr_plus_di = float(plus_di.iloc[-1]) if not pd.isna(plus_di.iloc[-1]) else 20.0
        curr_minus_di = float(minus_di.iloc[-1]) if not pd.isna(minus_di.iloc[-1]) else 20.0
        curr_atr = float(atr.iloc[-1]) if not pd.isna(atr.iloc[-1]) else 1.0
        curr_vwap = float(vwap.iloc[-1]) if not pd.isna(vwap.iloc[-1]) else last_price
        curr_ema_20 = float(ema["ema_20"].iloc[-1]) if not pd.isna(ema["ema_20"].iloc[-1]) else last_price
        curr_ema_50 = float(ema["ema_50"].iloc[-1]) if not pd.isna(ema["ema_50"].iloc[-1]) else last_price
        curr_ema_200 = float(ema["ema_200"].iloc[-1]) if not pd.isna(ema["ema_200"].iloc[-1]) else last_price
        curr_bb_upper = float(bb_upper.iloc[-1]) if not pd.isna(bb_upper.iloc[-1]) else last_price * 1.02
        curr_bb_lower = float(bb_lower.iloc[-1]) if not pd.isna(bb_lower.iloc[-1]) else last_price * 0.98

        # Evidence accumulation
        bullish_evidence = []
        bearish_evidence = []
        neutral_evidence = []
        conflicting_signals = []

        # Trend evidence
        if last_price > curr_ema_200:
            bullish_evidence.append(f"Price ({last_price:.2f}) trading above long-term 200 EMA ({curr_ema_200:.2f})")
        else:
            bearish_evidence.append(f"Price ({last_price:.2f}) trading below long-term 200 EMA ({curr_ema_200:.2f})")

        if curr_ema_20 > curr_ema_50:
            bullish_evidence.append("Short-term EMA (20) above medium-term EMA (50) showing positive alignment")
        else:
            bearish_evidence.append("Short-term EMA (20) below medium-term EMA (50) showing negative alignment")

        # VWAP evidence
        if last_price > curr_vwap:
            bullish_evidence.append(f"Price above intraday VWAP ({curr_vwap:.2f}) indicating institutional buyer dominance")
        else:
            bearish_evidence.append(f"Price below intraday VWAP ({curr_vwap:.2f}) indicating seller control relative to average volume")

        # Momentum evidence
        if curr_rsi > 50 and curr_plus_di > curr_minus_di:
            bullish_evidence.append(f"RSI at {curr_rsi:.1f} and +DI ({curr_plus_di:.1f}) exceeds -DI ({curr_minus_di:.1f})")
        elif curr_rsi < 50 and curr_minus_di > curr_plus_di:
            bearish_evidence.append(f"RSI at {curr_rsi:.1f} and -DI ({curr_minus_di:.1f}) exceeds +DI ({curr_plus_di:.1f})")
        else:
            neutral_evidence.append(f"RSI neutral at {curr_rsi:.1f}")

        # MACD evidence
        if curr_macd > curr_signal and curr_hist > 0:
            bullish_evidence.append("MACD line above signal with expanding positive histogram")
        elif curr_macd < curr_signal and curr_hist < 0:
            bearish_evidence.append("MACD line below signal with negative histogram pressure")

        # Conflict Detection: e.g. RSI oversold but in strong downtrend
        if curr_rsi < 30 and last_price < curr_ema_200 and curr_adx > 30:
            conflicting_signals.append(
                "RSI indicates oversold (<30), but ADX (>30) confirms a strong persistent downtrend. Do NOT blindly buy oversold."
            )
        elif curr_rsi > 70 and last_price > curr_ema_200 and curr_adx > 30:
            conflicting_signals.append(
                "RSI indicates overbought (>70), but market is in a strong momentum breakout above 200 EMA. Avoid premature shorting."
            )

        # Candlestick pattern evidence
        for p in patterns:
            if p["bias"] == "BULLISH":
                bullish_evidence.append(f"Candlestick pattern: {p['pattern']} ({p['description']})")
            elif p["bias"] == "BEARISH":
                bearish_evidence.append(f"Candlestick pattern: {p['pattern']} ({p['description']})")
            else:
                neutral_evidence.append(f"Candlestick pattern: {p['pattern']} ({p['description']})")

        return {
            "symbol_metrics": {
                "last_price": last_price,
                "open": last_open,
                "high": last_high,
                "low": last_low,
                "volume": last_volume,
                "vwap": round(curr_vwap, 2),
                "rsi_14": round(curr_rsi, 2),
                "macd": round(curr_macd, 4),
                "macd_signal": round(curr_signal, 4),
                "macd_histogram": round(curr_hist, 4),
                "adx_14": round(curr_adx, 2),
                "plus_di": round(curr_plus_di, 2),
                "minus_di": round(curr_minus_di, 2),
                "atr_14": round(curr_atr, 2),
                "relative_volume": round(rvol, 2),
                "historical_volatility": round(hist_vol, 4),
                "trend_slope_pct": round(slope, 3),
                "ema_20": round(curr_ema_20, 2),
                "ema_50": round(curr_ema_50, 2),
                "ema_200": round(curr_ema_200, 2),
                "bb_upper": round(curr_bb_upper, 2),
                "bb_lower": round(curr_bb_lower, 2),
            },
            "pivots": pivots,
            "fibonacci": fibs,
            "candlestick_patterns": patterns,
            "bullish_evidence": bullish_evidence,
            "bearish_evidence": bearish_evidence,
            "neutral_evidence": neutral_evidence,
            "conflicting_signals": conflicting_signals,
            "timeframe": timeframe,
            "data_quality": "VERIFIED",
        }
