"""Market data access via yfinance (price history, fundamentals, news)."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import pandas as pd

logger = logging.getLogger(__name__)

try:
    import yfinance as yf
except ImportError:  # pragma: no cover
    yf = None


def _require_yf() -> None:
    if yf is None:
        raise RuntimeError(
            "yfinance is not installed. Run `pip install -r requirements.txt`."
        )


def fetch_history(ticker: str, period: str = "1y", interval: str = "1d") -> pd.DataFrame:
    """Daily OHLCV history. Returns an empty DataFrame on failure."""
    _require_yf()
    try:
        df = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=True)
    except Exception as exc:  # network / parsing issues
        logger.warning("history fetch failed for %s: %s", ticker, exc)
        return pd.DataFrame()
    if df is None or df.empty:
        return pd.DataFrame()
    return df


def fetch_fundamentals(ticker: str) -> dict:
    """Key statistics from yfinance .info. Robust to missing/renamed keys."""
    _require_yf()
    keys = [
        "shortName",
        "longName",
        "sector",
        "industry",
        "marketCap",
        "trailingPE",
        "forwardPE",
        "pegRatio",
        "priceToBook",
        "returnOnEquity",
        "profitMargins",
        "earningsGrowth",
        "revenueGrowth",
        "debtToEquity",
        "dividendYield",
        "beta",
        "targetMeanPrice",
        "targetHighPrice",
        "targetLowPrice",
        "recommendationKey",
        "numberOfAnalystOpinions",
        "fiftyTwoWeekHigh",
        "fiftyTwoWeekLow",
    ]
    try:
        info = yf.Ticker(ticker).info or {}
    except Exception as exc:
        logger.warning("fundamentals fetch failed for %s: %s", ticker, exc)
        return {}
    return {k: info.get(k) for k in keys}


def fetch_news(ticker: str, limit: int = 5) -> list[dict]:
    """Recent news headlines. Handles both old and new yfinance schemas."""
    _require_yf()
    try:
        raw = yf.Ticker(ticker).news or []
    except Exception as exc:
        logger.warning("news fetch failed for %s: %s", ticker, exc)
        return []

    items: list[dict] = []
    for entry in raw[:limit]:
        # Newer yfinance nests fields under "content".
        content = entry.get("content", entry)
        title = content.get("title") or entry.get("title")
        if not title:
            continue
        publisher = (
            content.get("provider", {}).get("displayName")
            if isinstance(content.get("provider"), dict)
            else entry.get("publisher")
        )
        link = (
            content.get("canonicalUrl", {}).get("url")
            if isinstance(content.get("canonicalUrl"), dict)
            else entry.get("link")
        )
        ts = entry.get("providerPublishTime")
        pub_date = content.get("pubDate")
        when = None
        if ts:
            when = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
        elif isinstance(pub_date, str):
            when = pub_date[:10]
        items.append(
            {"title": title, "publisher": publisher, "link": link, "date": when}
        )
    return items


def fetch_market_cap(ticker: str) -> float | None:
    """Lightweight market-cap lookup used for ranking the universe."""
    _require_yf()
    try:
        fi = yf.Ticker(ticker).fast_info
        cap = getattr(fi, "market_cap", None)
        if cap:
            return float(cap)
    except Exception:
        pass
    try:
        return float((yf.Ticker(ticker).info or {}).get("marketCap") or 0) or None
    except Exception:
        return None
