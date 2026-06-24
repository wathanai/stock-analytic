"""News handling: fetch article bodies and score sentiment.

Two responsibilities:

1. ``enrich_articles`` downloads the main text of each headline's article so the
   analysis reads the story, not just the title. It prefers ``trafilatura`` for
   clean extraction and falls back to a lightweight ``<p>``-tag scrape; on any
   failure it leaves the body empty and the headline still stands.
2. ``keyword_sentiment`` gives a finance-tuned lexicon score in [-1, 1]. This is
   the rules-only sentiment path (used when Claude is unavailable) so that news
   moves the signal even without an API key.
"""
from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

_UA = (
    "Mozilla/5.0 (compatible; stock-analytic/1.0; +https://github.com/) "
    "Python-requests"
)

# Finance-oriented sentiment lexicon (word stems matched on word boundaries).
POSITIVE_WORDS = {
    "beat", "beats", "surge", "surges", "soar", "soars", "jump", "jumps",
    "rally", "rallies", "upgrade", "upgrades", "upgraded", "record", "growth",
    "profit", "profits", "outperform", "outperforms", "raises", "raised",
    "boost", "boosts", "strong", "bullish", "buyback", "buybacks", "gains",
    "rises", "rose", "tops", "expands", "expansion", "approval", "approved",
    "wins", "win", "milestone", "optimistic", "rebound", "rebounds", "dividend",
    "high", "highs", "accelerate", "accelerates", "momentum",
}
NEGATIVE_WORDS = {
    "miss", "misses", "missed", "plunge", "plunges", "plummet", "plummets",
    "slump", "slumps", "downgrade", "downgrades", "downgraded", "cut", "cuts",
    "lawsuit", "probe", "investigation", "fraud", "decline", "declines",
    "loss", "losses", "bearish", "warns", "warning", "falls", "fell", "drop",
    "drops", "recall", "recalls", "layoff", "layoffs", "weak", "weakness",
    "slashed", "default", "bankruptcy", "selloff", "tumble", "tumbles",
    "concern", "concerns", "risk", "risks", "halt", "halted", "delay", "delays",
    "subpoena", "sec", "antitrust", "fine", "fined", "low", "lows",
}

_WORD_RE = re.compile(r"[a-z']+")
_P_RE = re.compile(r"<p[^>]*>(.*?)</p>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def keyword_sentiment(text: str) -> float | None:
    """Lexicon sentiment in [-1, 1]; ``None`` when no signal words are present."""
    if not text:
        return None
    words = _WORD_RE.findall(text.lower())
    if not words:
        return None
    pos = sum(1 for w in words if w in POSITIVE_WORDS)
    neg = sum(1 for w in words if w in NEGATIVE_WORDS)
    total = pos + neg
    if total == 0:
        return None
    return (pos - neg) / total


def _extract_with_trafilatura(url: str) -> str | None:
    try:
        import trafilatura
    except ImportError:
        return None
    try:
        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            return None
        return trafilatura.extract(downloaded, include_comments=False) or None
    except Exception as exc:
        logger.debug("trafilatura failed for %s: %s", url, exc)
        return None


def _extract_with_requests(url: str, timeout: int) -> str | None:
    try:
        import requests
    except ImportError:
        return None
    try:
        resp = requests.get(url, timeout=timeout, headers={"User-Agent": _UA})
        resp.raise_for_status()
        html = resp.text
    except Exception as exc:
        logger.debug("requests fetch failed for %s: %s", url, exc)
        return None
    paragraphs = _P_RE.findall(html)
    text = " ".join(_TAG_RE.sub(" ", p) for p in paragraphs)
    text = _WS_RE.sub(" ", text).strip()
    return text or None


def fetch_article_text(url: str, timeout: int = 8, max_chars: int = 1500) -> str | None:
    if not url:
        return None
    text = _extract_with_trafilatura(url) or _extract_with_requests(url, timeout)
    if not text:
        return None
    text = _WS_RE.sub(" ", text).strip()
    return text[:max_chars]


def enrich_articles(
    news_items: list[dict], max_articles: int = 3, max_workers: int = 4
) -> list[dict]:
    """Attach a ``body`` field (article main text) to the first ``max_articles``.

    Mutates and returns the same list. Items beyond ``max_articles`` keep their
    headline only. Failures are silent — the headline remains usable.
    """
    targets = [n for n in news_items[:max_articles] if n.get("link")]
    if not targets:
        return news_items

    def _fetch(item: dict) -> None:
        item["body"] = fetch_article_text(item.get("link", "")) or ""

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        list(pool.map(_fetch, targets))
    return news_items


def aggregate_sentiment(news_items: list[dict]) -> float | None:
    """Keyword sentiment over all available headline + body text."""
    chunks = []
    for n in news_items:
        if n.get("title"):
            chunks.append(n["title"])
        if n.get("body"):
            chunks.append(n["body"])
    return keyword_sentiment(" ".join(chunks)) if chunks else None
