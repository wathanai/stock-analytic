"""Rules-based buy/sell scoring from technical features + fundamentals.

The score is a transparent, additive model in roughly [-100, +100]. Each
contributing factor is recorded so the reasoning can be explained (and so the
LLM layer has structured material to narrate from).
"""
from __future__ import annotations

from dataclasses import dataclass, field


# Max points (+/-) the news-sentiment factor can contribute to the score.
NEWS_WEIGHT = 14


@dataclass
class Factor:
    name: str
    points: float
    detail: str


@dataclass
class SignalResult:
    score: float
    label: str
    factors: list[Factor] = field(default_factory=list)
    expected_price: float | None = None
    upside_pct: float | None = None

    @property
    def bullish_reasons(self) -> list[str]:
        return [f.detail for f in self.factors if f.points > 0]

    @property
    def bearish_reasons(self) -> list[str]:
        return [f.detail for f in self.factors if f.points < 0]


def _label_for(score: float) -> str:
    if score >= 40:
        return "STRONG BUY"
    if score >= 15:
        return "BUY"
    if score > -15:
        return "HOLD"
    if score > -40:
        return "SELL"
    return "STRONG SELL"


def _num(value) -> float | None:
    try:
        if value is None:
            return None
        f = float(value)
        if f != f:  # NaN
            return None
        return f
    except (TypeError, ValueError):
        return None


def score_stock(
    features: dict, fundamentals: dict, news_sentiment: float | None = None
) -> SignalResult:
    """Combine technical features, fundamentals, and news into a signal.

    ``news_sentiment`` is an optional value in [-1, 1] (negative = bearish news,
    positive = bullish). It contributes a weighted factor so headlines actually
    move the label/target, not just the narrative. ``None`` means "no news
    signal" and contributes nothing.
    """
    factors: list[Factor] = []

    def add(name: str, points: float, detail: str) -> None:
        if points:
            factors.append(Factor(name, round(points, 1), detail))

    price = _num(features.get("price"))
    sma20 = _num(features.get("sma20"))
    sma50 = _num(features.get("sma50"))
    sma200 = _num(features.get("sma200"))
    rsi = _num(features.get("rsi"))
    macd_hist = _num(features.get("macd_hist"))
    boll_pos = _num(features.get("boll_pos"))
    ret_3m = _num(features.get("ret_3m"))
    pct_from_high = _num(features.get("pct_from_high"))
    volume = _num(features.get("volume"))
    avg_volume = _num(features.get("avg_volume"))

    # --- Trend (moving averages) ---
    if price is not None and sma50 is not None:
        if price > sma50:
            add("trend_50", 10, "Price above 50-day average (short-term uptrend)")
        else:
            add("trend_50", -10, "Price below 50-day average (short-term downtrend)")
    if price is not None and sma200 is not None:
        if price > sma200:
            add("trend_200", 12, "Price above 200-day average (long-term uptrend)")
        else:
            add("trend_200", -12, "Price below 200-day average (long-term downtrend)")
    if sma50 is not None and sma200 is not None:
        if sma50 > sma200:
            add("golden_cross", 6, "50-day above 200-day (golden-cross structure)")
        else:
            add("death_cross", -6, "50-day below 200-day (death-cross structure)")

    # --- Momentum (RSI) ---
    if rsi is not None:
        if rsi < 30:
            add("rsi", 12, f"RSI {rsi:.0f}: oversold, mean-reversion upside")
        elif rsi < 45:
            add("rsi", 6, f"RSI {rsi:.0f}: below neutral, room to run")
        elif rsi > 70:
            add("rsi", -12, f"RSI {rsi:.0f}: overbought, pullback risk")
        elif rsi > 60:
            add("rsi", -5, f"RSI {rsi:.0f}: extended above neutral")

    # --- MACD ---
    if macd_hist is not None:
        if macd_hist > 0:
            add("macd", 8, "MACD histogram positive (bullish momentum)")
        else:
            add("macd", -8, "MACD histogram negative (bearish momentum)")

    # --- Bollinger position ---
    if boll_pos is not None:
        if boll_pos < 0.1:
            add("bollinger", 6, "Near lower Bollinger band (stretched low)")
        elif boll_pos > 0.9:
            add("bollinger", -6, "Near upper Bollinger band (stretched high)")

    # --- Medium-term return ---
    if ret_3m is not None:
        if ret_3m > 10:
            add("momentum_3m", 6, f"Strong 3-month momentum (+{ret_3m:.0f}%)")
        elif ret_3m < -10:
            add("momentum_3m", -6, f"Weak 3-month performance ({ret_3m:.0f}%)")

    # --- Distance from 52-week high ---
    if pct_from_high is not None and pct_from_high < -25:
        add(
            "drawdown",
            5,
            f"{abs(pct_from_high):.0f}% below 52-week high (potential value)",
        )

    # --- Volume confirmation ---
    if volume is not None and avg_volume:
        if volume > 1.5 * avg_volume:
            add("volume", 3, "Above-average volume (conviction)")

    # --- Fundamentals ---
    pe = _num(fundamentals.get("trailingPE"))
    fwd_pe = _num(fundamentals.get("forwardPE"))
    peg = _num(fundamentals.get("pegRatio"))
    roe = _num(fundamentals.get("returnOnEquity"))
    margin = _num(fundamentals.get("profitMargins"))
    earnings_growth = _num(fundamentals.get("earningsGrowth"))
    rev_growth = _num(fundamentals.get("revenueGrowth"))
    debt_to_equity = _num(fundamentals.get("debtToEquity"))

    if pe is not None:
        if 0 < pe < 15:
            add("valuation_pe", 8, f"Low P/E ({pe:.1f}): inexpensive vs. earnings")
        elif pe > 40:
            add("valuation_pe", -8, f"High P/E ({pe:.1f}): rich valuation")
        elif pe < 0:
            add("valuation_pe", -6, "Negative earnings (unprofitable trailing 12m)")
    if peg is not None and 0 < peg < 1:
        add("peg", 6, f"PEG {peg:.2f} < 1 (growth cheap relative to price)")
    if fwd_pe is not None and pe is not None and 0 < fwd_pe < pe:
        add("fwd_pe", 4, "Forward P/E below trailing (earnings expected to grow)")
    if roe is not None:
        if roe > 0.20:
            add("roe", 6, f"High ROE ({roe * 100:.0f}%): efficient capital use")
        elif roe < 0:
            add("roe", -5, "Negative return on equity")
    if margin is not None and margin > 0.20:
        add("margin", 4, f"Strong profit margin ({margin * 100:.0f}%)")
    if earnings_growth is not None:
        if earnings_growth > 0.15:
            add("eps_growth", 6, f"Earnings growing ({earnings_growth * 100:.0f}% YoY)")
        elif earnings_growth < -0.10:
            add("eps_growth", -6, f"Earnings declining ({earnings_growth * 100:.0f}% YoY)")
    if rev_growth is not None and rev_growth > 0.15:
        add("rev_growth", 4, f"Revenue growing ({rev_growth * 100:.0f}% YoY)")
    if debt_to_equity is not None and debt_to_equity > 200:
        add("leverage", -4, f"High debt/equity ({debt_to_equity:.0f}%)")

    # --- News sentiment ---
    if news_sentiment is not None:
        s = max(-1.0, min(1.0, float(news_sentiment)))
        points = round(s * NEWS_WEIGHT)
        if points:
            mood = "Positive" if points > 0 else "Negative"
            add("news", points, f"{mood} recent-news sentiment ({s:+.2f})")

    score = max(-100.0, min(100.0, sum(f.points for f in factors)))
    result = SignalResult(score=round(score, 1), label=_label_for(score), factors=factors)
    result.expected_price, result.upside_pct = estimate_target(
        price, fundamentals, score
    )
    return result


def estimate_target(
    price: float | None, fundamentals: dict, score: float
) -> tuple[float | None, float | None]:
    """Blend the analyst mean target (if any) with a score-implied move.

    Falls back to a purely score-driven projection when no analyst target is
    available. The score-implied move is capped to a sensible 12-month band.
    """
    if price is None or price <= 0:
        return None, None

    analyst = _num(fundamentals.get("targetMeanPrice"))
    # Score in [-100, 100] -> implied 12m move in roughly [-25%, +25%].
    implied_move = max(-0.25, min(0.25, score / 400.0))
    technical_target = price * (1 + implied_move)

    if analyst and analyst > 0:
        target = 0.6 * analyst + 0.4 * technical_target
    else:
        target = technical_target

    upside = (target / price - 1) * 100
    return round(target, 2), round(upside, 1)
