"""Orchestration: fetch data, compute signals, optionally enrich with Claude."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import data, llm, news as news_mod
from .config import Settings
from .indicators import compute_features
from .signals import score_stock

logger = logging.getLogger(__name__)


def _signal_dict(sig, sentiment, sentiment_source) -> dict:
    return {
        "label": sig.label,
        "score": sig.score,
        "expected_price": sig.expected_price,
        "upside_pct": sig.upside_pct,
        "bullish_reasons": sig.bullish_reasons,
        "bearish_reasons": sig.bearish_reasons,
        "news_sentiment_score": sentiment,
        "news_sentiment_source": sentiment_source,
    }


def analyze_ticker(
    ticker: str, period: str = "1y", fetch_articles: bool = True, max_articles: int = 3
) -> dict | None:
    """Full single-ticker analysis (no LLM): prices, fundamentals, news, score.

    News sentiment is computed from a finance keyword lexicon over the headlines
    (and article bodies when ``fetch_articles`` is on) and folded into the score.
    """
    hist = data.fetch_history(ticker, period=period)
    if hist.empty:
        logger.warning("No price history for %s; skipping.", ticker)
        return None

    features = compute_features(hist)
    fundamentals = data.fetch_fundamentals(ticker)
    news = data.fetch_news(ticker, limit=5)
    if fetch_articles and news:
        news = news_mod.enrich_articles(news, max_articles=max_articles)

    sentiment = news_mod.aggregate_sentiment(news)
    sig = score_stock(features, fundamentals, news_sentiment=sentiment)

    name = fundamentals.get("shortName") or fundamentals.get("longName") or ticker
    return {
        "ticker": ticker,
        "name": name,
        "sector": fundamentals.get("sector"),
        "price": features.get("price"),
        "features": features,
        "fundamentals": fundamentals,
        "news": news,
        "signal": _signal_dict(sig, sentiment, "keyword" if sentiment is not None else None),
    }


def analyze_universe(
    tickers: list[str],
    settings: Settings,
    period: str = "1y",
    max_workers: int = 8,
    use_llm: bool = True,
    fetch_articles: bool = True,
    max_articles: int = 3,
    progress=None,
) -> list[dict]:
    """Analyze every ticker (threaded I/O), then enrich + rank by score."""
    analyses: list[dict] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(analyze_ticker, t, period, fetch_articles, max_articles): t
            for t in tickers
        }
        for fut in as_completed(futures):
            result = fut.result()
            if result:
                analyses.append(result)
            if progress:
                progress(futures[fut])

    # LLM enrichment (batched) overlays narrative reasons, judges news sentiment
    # from the article text, and may refine the price target. When Claude returns
    # a sentiment score we re-run the (pure) scorer so the news read by Claude
    # actually moves the label/target, then keep Claude's price as the headline.
    if use_llm and settings.llm_enabled:
        enrichment = llm.enrich(analyses, settings)
        for a in analyses:
            extra = enrichment.get(a["ticker"])
            if not extra:
                continue
            a["signal"]["reason"] = extra.get("reason")
            a["signal"]["news_sentiment"] = extra.get("news_sentiment")
            a["signal"]["confidence"] = extra.get("confidence")

            llm_sent = extra.get("news_sentiment_score")
            if isinstance(llm_sent, (int, float)):
                resig = score_stock(
                    a["features"], a["fundamentals"], news_sentiment=float(llm_sent)
                )
                # update() only overwrites the recomputed keys, so the reason /
                # sentiment / confidence set just above are preserved.
                a["signal"].update(_signal_dict(resig, float(llm_sent), "claude"))

            llm_price = extra.get("expected_price")
            if isinstance(llm_price, (int, float)) and llm_price > 0:
                a["signal"]["expected_price"] = round(float(llm_price), 2)
                price = a.get("price")
                if price:
                    a["signal"]["upside_pct"] = round((llm_price / price - 1) * 100, 1)

    analyses.sort(key=lambda a: a["signal"]["score"], reverse=True)
    return analyses
