"""Claude-assisted reasoning: turn structured metrics + news into narrative.

The LLM does NOT decide the buy/sell label — that stays deterministic and
explainable in signals.py. Claude's job is to (a) synthesize the technical and
fundamental factors plus recent news into a concise human reason, (b) gauge
news sentiment, and (c) optionally refine the expected price. This keeps the
signal trustworthy while making the output readable.
"""
from __future__ import annotations

import json
import logging

from .config import Settings

logger = logging.getLogger(__name__)

_SYSTEM = (
    "You are an equity research assistant. You are given pre-computed technical "
    "and fundamental signals for several US stocks, plus recent news (headlines "
    "and article excerpts). For each ticker: (a) write a concise, specific 1-2 "
    "sentence rationale that synthesizes the factors and the news, (b) judge the "
    "news sentiment as a label AND a number in [-1, 1] (negative = bearish news, "
    "positive = bullish), basing it on what the articles actually say, and (c) "
    "give a 12-month expected price. Weigh the news materially. Be balanced and "
    "avoid hype. This is informational analysis, not financial advice. "
    "Return ONLY valid JSON."
)


def _build_payload(analyses: list[dict]) -> list[dict]:
    """Compact, token-efficient representation for the prompt."""
    payload = []
    for a in analyses:
        sig = a["signal"]
        payload.append(
            {
                "ticker": a["ticker"],
                "name": a.get("name"),
                "signal": sig["label"],
                "score": sig["score"],
                "price": a.get("price"),
                "base_expected_price": sig.get("expected_price"),
                "bullish": sig.get("bullish_reasons", [])[:5],
                "bearish": sig.get("bearish_reasons", [])[:5],
                "fundamentals": {
                    k: a["fundamentals"].get(k)
                    for k in ("trailingPE", "forwardPE", "returnOnEquity",
                              "earningsGrowth", "revenueGrowth", "targetMeanPrice",
                              "recommendationKey")
                    if a["fundamentals"].get(k) is not None
                },
                "news": [
                    {"title": n.get("title"), "excerpt": (n.get("body") or "")[:600]}
                    for n in a.get("news", [])[:4]
                ],
            }
        )
    return payload


def _prompt(payload: list[dict]) -> str:
    schema = (
        '[{"ticker": "AAA", "reason": "...", '
        '"news_sentiment": "positive|neutral|negative", '
        '"news_sentiment_score": 0.0, '
        '"expected_price": 123.45, "confidence": "high|medium|low"}]'
    )
    return (
        "Here are the stocks with pre-computed signals and recent news "
        "(title + article excerpt):\n\n"
        + json.dumps(payload, indent=2)
        + "\n\nReturn a JSON array, one object per ticker, matching this schema:\n"
        + schema
        + "\nKeep each reason under 45 words. news_sentiment_score is a number in "
        "[-1, 1] reflecting the news. expected_price is your 12-month target as a "
        "number; if unsure, echo base_expected_price."
    )


def _extract_json(text: str):
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1:
        text = text[start : end + 1]
    return json.loads(text)


def enrich(analyses: list[dict], settings: Settings, batch_size: int = 12) -> dict[str, dict]:
    """Return {ticker: {reason, news_sentiment, expected_price, confidence}}.

    Returns an empty dict (graceful) if the LLM is disabled or unavailable.
    """
    if not settings.llm_enabled:
        return {}
    try:
        from anthropic import Anthropic
    except ImportError:
        logger.warning("anthropic SDK not installed; skipping LLM enrichment.")
        return {}

    client = Anthropic(api_key=settings.anthropic_api_key)
    results: dict[str, dict] = {}

    for i in range(0, len(analyses), batch_size):
        batch = analyses[i : i + batch_size]
        payload = _build_payload(batch)
        try:
            resp = client.messages.create(
                model=settings.llm_model,
                max_tokens=3000,
                system=_SYSTEM,
                messages=[{"role": "user", "content": _prompt(payload)}],
            )
            text = "".join(
                block.text for block in resp.content if getattr(block, "type", "") == "text"
            )
            parsed = _extract_json(text)
            for obj in parsed:
                tk = str(obj.get("ticker", "")).upper()
                if tk:
                    results[tk] = obj
        except Exception as exc:
            logger.warning("LLM enrichment failed for batch %s: %s", i // batch_size, exc)
            continue

    return results
