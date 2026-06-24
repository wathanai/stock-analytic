import numpy as np
import pandas as pd

from stockanalytic.indicators import compute_features, rsi, sma


def _synthetic_history(n=300, start=100.0, drift=0.3, seed=1):
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 0.5, n)
    closes = start + np.cumsum(np.full(n, drift) + noise)
    closes = np.maximum(closes, 1.0)
    idx = pd.date_range("2023-01-01", periods=n, freq="B")
    return pd.DataFrame(
        {
            "Open": closes,
            "High": closes * 1.01,
            "Low": closes * 0.99,
            "Close": closes,
            "Volume": rng.integers(1_000_000, 5_000_000, n).astype(float),
        },
        index=idx,
    )


def test_sma_basic():
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    out = sma(s, 2)
    assert np.isnan(out.iloc[0])
    assert out.iloc[1] == 1.5
    assert out.iloc[4] == 4.5


def test_rsi_bounds():
    df = _synthetic_history()
    r = rsi(df["Close"]).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_rsi_all_gains_is_100():
    s = pd.Series(np.arange(1, 50, dtype=float))
    r = rsi(s).dropna()
    assert r.iloc[-1] == 100.0


def test_compute_features_keys_and_trend():
    df = _synthetic_history(drift=0.5)  # strong uptrend
    feats = compute_features(df)
    for key in ("price", "sma50", "sma200", "rsi", "macd_hist", "ret_3m"):
        assert key in feats
    # Uptrend: price should sit above the long average.
    assert feats["price"] > feats["sma200"]


def test_compute_features_empty():
    assert compute_features(pd.DataFrame()) == {}
