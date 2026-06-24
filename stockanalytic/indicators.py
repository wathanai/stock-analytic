"""Technical indicators computed from a price history DataFrame.

All functions operate on pandas Series/DataFrames and are pure (no network),
which makes them easy to unit-test with synthetic data.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window=window, min_periods=window).mean()


def ema(series: pd.Series, window: int) -> pd.Series:
    return series.ewm(span=window, adjust=False).mean()


def rsi(series: pd.Series, window: int = 14) -> pd.Series:
    """Relative Strength Index (Wilder's smoothing)."""
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out = 100 - (100 / (1 + rs))
    # When there are no losses, RSI is 100; when no gains, RSI is 0.
    out = out.where(avg_loss != 0, 100.0)
    out = out.where(avg_gain != 0, out.where(avg_loss == 0, 0.0))
    return out


def macd(
    series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> pd.DataFrame:
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    hist = macd_line - signal_line
    return pd.DataFrame({"macd": macd_line, "signal": signal_line, "hist": hist})


def bollinger(series: pd.Series, window: int = 20, num_std: float = 2.0) -> pd.DataFrame:
    mid = sma(series, window)
    std = series.rolling(window=window, min_periods=window).std()
    upper = mid + num_std * std
    lower = mid - num_std * std
    return pd.DataFrame({"mid": mid, "upper": upper, "lower": lower})


def atr(df: pd.DataFrame, window: int = 14) -> pd.Series:
    """Average True Range; expects High/Low/Close columns."""
    high, low, close = df["High"], df["Low"], df["Close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [(high - low), (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    return tr.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()


def _last(series: pd.Series) -> float | None:
    series = series.dropna()
    if series.empty:
        return None
    return float(series.iloc[-1])


def compute_features(df: pd.DataFrame) -> dict:
    """Reduce a price-history DataFrame to a flat dict of latest indicator values.

    Expects columns: Open, High, Low, Close, Volume (yfinance default).
    Returns a dict with the most recent values plus a few derived ratios.
    """
    if df is None or df.empty or "Close" not in df:
        return {}

    close = df["Close"].astype(float)
    volume = df["Volume"].astype(float) if "Volume" in df else pd.Series(dtype=float)

    macd_df = macd(close)
    boll = bollinger(close)
    rsi_series = rsi(close)

    price = _last(close)
    sma20 = _last(sma(close, 20))
    sma50 = _last(sma(close, 50))
    sma200 = _last(sma(close, 200))

    high_52w = float(close.tail(252).max()) if len(close) else None
    low_52w = float(close.tail(252).min()) if len(close) else None

    vol = _last(volume) if not volume.empty else None
    avg_vol = _last(sma(volume, 20)) if not volume.empty else None

    boll_lower = _last(boll["lower"])
    boll_upper = _last(boll["upper"])
    boll_pos = None
    if price is not None and boll_lower is not None and boll_upper is not None:
        span = boll_upper - boll_lower
        if span > 0:
            boll_pos = (price - boll_lower) / span  # 0 = lower band, 1 = upper band

    pct_from_high = None
    if price is not None and high_52w:
        pct_from_high = (price - high_52w) / high_52w * 100

    pct_from_low = None
    if price is not None and low_52w:
        pct_from_low = (price - low_52w) / low_52w * 100

    # Recent momentum
    def pct_change(periods: int) -> float | None:
        s = close.dropna()
        if len(s) <= periods:
            return None
        return float((s.iloc[-1] / s.iloc[-1 - periods] - 1) * 100)

    return {
        "price": price,
        "sma20": sma20,
        "sma50": sma50,
        "sma200": sma200,
        "rsi": _last(rsi_series),
        "macd": _last(macd_df["macd"]),
        "macd_signal": _last(macd_df["signal"]),
        "macd_hist": _last(macd_df["hist"]),
        "boll_pos": boll_pos,
        "high_52w": high_52w,
        "low_52w": low_52w,
        "pct_from_high": pct_from_high,
        "pct_from_low": pct_from_low,
        "volume": vol,
        "avg_volume": avg_vol,
        "ret_1m": pct_change(21),
        "ret_3m": pct_change(63),
        "ret_6m": pct_change(126),
    }
