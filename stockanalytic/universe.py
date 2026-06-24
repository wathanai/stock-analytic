"""Selection of the stock universe to analyze.

For the S&P 500 / Nasdaq presets we rank a curated pool of large caps by live
market cap and take the top N. This avoids 500 network calls while staying
representative; the pool rarely changes. Custom watchlists are read verbatim.
"""
from __future__ import annotations

import logging

from .data import fetch_market_cap

logger = logging.getLogger(__name__)

# A broad pool of the largest US-listed companies. Ranked by live market cap at
# runtime so the actual "top 50" reflects current valuations.
SP500_LARGE_CAP_POOL = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "BRK-B", "TSLA", "AVGO",
    "LLY", "JPM", "V", "UNH", "XOM", "MA", "JNJ", "PG", "HD", "COST", "ORCL",
    "MRK", "ABBV", "CVX", "ADBE", "CRM", "BAC", "KO", "PEP", "WMT", "NFLX",
    "AMD", "TMO", "MCD", "CSCO", "ACN", "ABT", "LIN", "DHR", "WFC", "DIS",
    "INTC", "VZ", "TXN", "QCOM", "PM", "NEE", "CAT", "IBM", "GE", "NOW",
    "AMGN", "UNP", "COP", "BA", "HON", "PFE", "SPGI", "LOW", "GS", "ISRG",
    "INTU", "AMAT", "BKNG", "AXP", "BLK", "T", "ELV", "SYK", "PLD", "MS",
    "MDT", "GILD", "ADP", "C", "VRTX", "REGN", "LMT", "TJX", "MMC", "CB",
]

# Tech-heavy subset for the Nasdaq-100 preset.
NASDAQ100_POOL = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "COST",
    "NFLX", "AMD", "PEP", "ADBE", "CSCO", "INTC", "TXN", "QCOM", "AMAT",
    "INTU", "BKNG", "ISRG", "AMGN", "GILD", "VRTX", "REGN", "ADP", "MU",
    "LRCX", "ADI", "PANW", "KLAC", "SNPS", "CDNS", "MELI", "ABNB", "MAR",
    "CRWD", "FTNT", "ORLY", "CTAS", "NXPI", "PYPL", "MNST", "ASML", "MRVL",
    "WDAY", "ROP", "DXCM", "PCAR", "CPRT", "ODFL", "FAST", "ROST", "IDXX",
    "DDOG", "TEAM", "KDP", "CSGP", "ON", "EA",
]


def get_universe(
    preset: str = "sp500", top_n: int = 50, custom: list[str] | None = None
) -> list[str]:
    if custom:
        return [t.strip().upper() for t in custom if t.strip()][:top_n]

    preset = preset.lower()
    if preset in ("nasdaq", "nasdaq100", "nasdaq-100"):
        pool = NASDAQ100_POOL
    else:
        pool = SP500_LARGE_CAP_POOL

    ranked = _rank_by_market_cap(pool)
    return ranked[:top_n]


def _rank_by_market_cap(tickers: list[str]) -> list[str]:
    caps: dict[str, float] = {}
    for t in tickers:
        cap = fetch_market_cap(t)
        if cap:
            caps[t] = cap
    if not caps:
        # Network unavailable: fall back to the pool's existing order.
        logger.warning("Could not fetch market caps; using static pool order.")
        return list(tickers)
    ranked = sorted(tickers, key=lambda t: caps.get(t, 0.0), reverse=True)
    return ranked
