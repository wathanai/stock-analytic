"""Orchestration: fetch data, compute signals, optionally enrich with Claude."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import data, llm
from .config import Settings
from .indicators import compute_features
from .signals import score_stock

logger = logging.getLogger(__name__)


def analyze_ticker(ticker: str, period: str = "1y") -> dict | None:
    """Full single-ticker analysis without LLM enrichment."""
    hist = data.fetch_history(ticker, period=period)
    if hist.empty:
        logger.warning("No price history for %s; skipping.", ticker)
        return None

    features = compute_features(hist)
    fundamentals = data.fetch_fundamentals(ticker)
    news = data.fetch_news(ticker, limit=5)
    sig = score_stock(features, fundamentals)

    name = fundamentals.get("shortName") or fundamentals.get("longName") or ticker
    return {
        "ticker": ticker,
        "name": name,
        "sector": fundamentals.get("sector"),
        "price": features.get("price"),
        "features": features,
        "fundamentals": fundamentals,
        "news": news,
        "signal": {
            "label": sig.label,
            "score": sig.score,
            "expected_price": sig.expected_price,
            "upside_pct": sig.upside_pct,
            "bullish_reasons": sig.bullish_reasons,
            "bearish_reasons": sig.bearish_reasons,
        },
    }


def analyze_universe(
    tickers: list[str],
    settings: Settings,
    period: str = "1y",
    max_workers: int = 8,
    use_llm: bool = True,
    progress=None,
) -> list[dict]:
    """Analyze every ticker (threaded I/O), then enrich + rank by score."""
    analyses: list[dict] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(analyze_ticker, t, period): t for t in tickers}
        for fut in as_completed(futures):
            result = fut.result()
            if result:
                analyses.append(result)
            if progress:
                progress(futures[fut])

    # LLM enrichment (batched) overlays narrative reasons + refined targets.
    if use_llm and settings.llm_enabled:
        enrichment = llm.enrich(analyses, settings)
        for a in analyses:
            extra = enrichment.get(a["ticker"])
            if not extra:
                continue
            a["signal"]["reason"] = extra.get("reason")
            a["signal"]["news_sentiment"] = extra.get("news_sentiment")
            a["signal"]["confidence"] = extra.get("confidence")
            llm_price = extra.get("expected_price")
            if isinstance(llm_price, (int, float)) and llm_price > 0:
                a["signal"]["expected_price"] = round(float(llm_price), 2)
                price = a.get("price")
                if price:
                    a["signal"]["upside_pct"] = round((llm_price / price - 1) * 100, 1)

    analyses.sort(key=lambda a: a["signal"]["score"], reverse=True)
    return analyses
