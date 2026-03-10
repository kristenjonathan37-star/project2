"""
Technical indicators calculation using the `ta` library and pandas.
Returns a human-readable summary suitable for Claude AI analysis.
"""

from __future__ import annotations

import pandas as pd
import ta
from dataclasses import dataclass


@dataclass
class IndicatorSummary:
    symbol: str
    timeframe: str
    current_price: float
    price_change_pct_24h: float

    # Trend indicators
    ema_20: float
    ema_50: float
    ema_200: float
    trend: str  # "uptrend" | "downtrend" | "sideways"

    # Momentum
    rsi_14: float
    macd: float
    macd_signal: float
    macd_histogram: float

    # Volatility
    bb_upper: float
    bb_middle: float
    bb_lower: float
    bb_width: float
    atr_14: float

    # Volume
    volume_sma_20: float
    current_volume: float
    volume_ratio: float  # current / sma

    # Support / Resistance (simple swing highs/lows)
    support: float
    resistance: float

    def to_text(self) -> str:
        """Render the summary as structured text for Claude."""
        trend_emoji = {"uptrend": "📈", "downtrend": "📉", "sideways": "➡️"}.get(
            self.trend, ""
        )
        rsi_note = (
            "overbought" if self.rsi_14 > 70
            else "oversold" if self.rsi_14 < 30
            else "neutral"
        )
        macd_cross = (
            "bullish crossover" if self.macd > self.macd_signal
            else "bearish crossover"
        )
        bb_position = (
            "near upper band (overbought zone)" if self.current_price >= self.bb_upper * 0.98
            else "near lower band (oversold zone)" if self.current_price <= self.bb_lower * 1.02
            else "within bands"
        )
        vol_note = (
            f"{'high' if self.volume_ratio > 1.5 else 'low' if self.volume_ratio < 0.5 else 'average'} "
            f"(×{self.volume_ratio:.2f} vs 20-period avg)"
        )

        return f"""
=== {self.symbol} [{self.timeframe}] ===
Price      : ${self.current_price:,.4f}  ({self.price_change_pct_24h:+.2f}% 24 h)
Trend      : {self.trend} {trend_emoji}

--- Moving Averages ---
EMA 20     : ${self.ema_20:,.4f}  (price {'above' if self.current_price > self.ema_20 else 'below'})
EMA 50     : ${self.ema_50:,.4f}  (price {'above' if self.current_price > self.ema_50 else 'below'})
EMA 200    : ${self.ema_200:,.4f}  (price {'above' if self.current_price > self.ema_200 else 'below'})

--- Momentum ---
RSI(14)    : {self.rsi_14:.1f}  → {rsi_note}
MACD       : {self.macd:.6f}  Signal: {self.macd_signal:.6f}  Histogram: {self.macd_histogram:.6f}
MACD note  : {macd_cross}

--- Volatility ---
Bollinger  : Upper ${self.bb_upper:,.4f} | Mid ${self.bb_middle:,.4f} | Lower ${self.bb_lower:,.4f}
BB Width   : {self.bb_width:.4f}  Position: {bb_position}
ATR(14)    : ${self.atr_14:,.4f}

--- Volume ---
Volume     : {vol_note}

--- Key Levels ---
Resistance : ${self.resistance:,.4f}
Support    : ${self.support:,.4f}
""".strip()


def compute_indicators(symbol: str, timeframe: str, df: pd.DataFrame) -> IndicatorSummary:
    """
    Compute technical indicators from an OHLCV DataFrame.

    df must have columns: open, high, low, close, volume  (lowercase)
    Index should be DatetimeIndex sorted ascending.
    """
    if len(df) < 50:
        raise ValueError(f"Need at least 50 candles, got {len(df)}")

    close = df["close"]
    high = df["high"]
    low = df["low"]
    volume = df["volume"]

    # --- EMAs ---
    ema20 = ta.trend.ema_indicator(close, window=20).iloc[-1]
    ema50 = ta.trend.ema_indicator(close, window=50).iloc[-1]
    ema200_series = ta.trend.ema_indicator(close, window=200)
    ema200 = ema200_series.iloc[-1] if len(df) >= 200 else ema50  # fallback

    # Trend classification
    current = close.iloc[-1]
    if current > ema20 > ema50:
        trend = "uptrend"
    elif current < ema20 < ema50:
        trend = "downtrend"
    else:
        trend = "sideways"

    # --- RSI ---
    rsi = ta.momentum.rsi(close, window=14).iloc[-1]

    # --- MACD ---
    macd_ind = ta.trend.MACD(close)
    macd_val = macd_ind.macd().iloc[-1]
    macd_sig = macd_ind.macd_signal().iloc[-1]
    macd_hist = macd_ind.macd_diff().iloc[-1]

    # --- Bollinger Bands ---
    bb = ta.volatility.BollingerBands(close, window=20, window_dev=2)
    bb_upper = bb.bollinger_hband().iloc[-1]
    bb_middle = bb.bollinger_mavg().iloc[-1]
    bb_lower = bb.bollinger_lband().iloc[-1]
    bb_width = (bb_upper - bb_lower) / bb_middle if bb_middle != 0 else 0

    # --- ATR ---
    atr = ta.volatility.AverageTrueRange(high, low, close, window=14).average_true_range().iloc[-1]

    # --- Volume ---
    vol_sma = volume.rolling(20).mean().iloc[-1]
    cur_vol = volume.iloc[-1]
    vol_ratio = cur_vol / vol_sma if vol_sma != 0 else 1.0

    # --- 24h price change (approximate from candles) ---
    candles_per_day = {"1m": 1440, "5m": 288, "15m": 96, "30m": 48, "1h": 24, "4h": 6, "1d": 1}
    lookback = candles_per_day.get(timeframe, 24)
    if len(df) >= lookback + 1:
        price_24h_ago = close.iloc[-(lookback + 1)]
        price_change_pct = (current - price_24h_ago) / price_24h_ago * 100
    else:
        price_change_pct = 0.0

    # --- Support / Resistance (recent swing highs/lows over last 20 bars) ---
    recent = df.tail(20)
    resistance = float(recent["high"].max())
    support = float(recent["low"].min())

    return IndicatorSummary(
        symbol=symbol,
        timeframe=timeframe,
        current_price=float(current),
        price_change_pct_24h=float(price_change_pct),
        ema_20=float(ema20),
        ema_50=float(ema50),
        ema_200=float(ema200),
        trend=trend,
        rsi_14=float(rsi),
        macd=float(macd_val),
        macd_signal=float(macd_sig),
        macd_histogram=float(macd_hist),
        bb_upper=float(bb_upper),
        bb_middle=float(bb_middle),
        bb_lower=float(bb_lower),
        bb_width=float(bb_width),
        atr_14=float(atr),
        volume_sma_20=float(vol_sma),
        current_volume=float(cur_vol),
        volume_ratio=float(vol_ratio),
        support=support,
        resistance=resistance,
    )
