from stockanalytic.signals import estimate_target, score_stock


def test_bullish_setup_scores_buy():
    features = {
        "price": 110,
        "sma20": 105,
        "sma50": 100,
        "sma200": 90,
        "rsi": 35,
        "macd_hist": 1.2,
        "boll_pos": 0.2,
        "ret_3m": 12,
        "pct_from_high": -5,
        "volume": 3_000_000,
        "avg_volume": 1_500_000,
    }
    fundamentals = {
        "trailingPE": 12,
        "forwardPE": 10,
        "pegRatio": 0.8,
        "returnOnEquity": 0.25,
        "profitMargins": 0.22,
        "earningsGrowth": 0.20,
        "revenueGrowth": 0.18,
        "targetMeanPrice": 130,
    }
    result = score_stock(features, fundamentals)
    assert result.score > 15
    assert result.label in ("BUY", "STRONG BUY")
    assert result.expected_price is not None
    assert result.bullish_reasons


def test_bearish_setup_scores_sell():
    features = {
        "price": 80,
        "sma20": 85,
        "sma50": 95,
        "sma200": 110,
        "rsi": 78,
        "macd_hist": -1.5,
        "boll_pos": 0.95,
        "ret_3m": -15,
        "pct_from_high": -30,
    }
    fundamentals = {
        "trailingPE": 55,
        "returnOnEquity": -0.05,
        "earningsGrowth": -0.20,
        "debtToEquity": 250,
    }
    result = score_stock(features, fundamentals)
    assert result.score < -15
    assert result.label in ("SELL", "STRONG SELL")
    assert result.bearish_reasons


def test_neutral_is_hold():
    result = score_stock({"price": 100}, {})
    assert result.label == "HOLD"


def test_estimate_target_blends_analyst():
    target, upside = estimate_target(100, {"targetMeanPrice": 120}, score=40)
    assert target is not None and target > 100
    assert upside is not None and upside > 0


def test_estimate_target_no_price():
    assert estimate_target(None, {}, 50) == (None, None)
