"""Rendering: rich console tables/detail + markdown and JSON export."""
from __future__ import annotations

import json
from datetime import datetime

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

_SIGNAL_STYLE = {
    "STRONG BUY": "bold green",
    "BUY": "green",
    "HOLD": "yellow",
    "SELL": "red",
    "STRONG SELL": "bold red",
}


def _fmt(value, fmt="{:.2f}", dash="—"):
    if value is None:
        return dash
    try:
        return fmt.format(value)
    except (TypeError, ValueError):
        return str(value)


def _reason_text(a: dict) -> str:
    sig = a["signal"]
    if sig.get("reason"):
        return sig["reason"]
    bull = sig.get("bullish_reasons", [])
    bear = sig.get("bearish_reasons", [])
    parts = []
    if bull:
        parts.append("Bullish: " + "; ".join(bull[:3]))
    if bear:
        parts.append("Bearish: " + "; ".join(bear[:3]))
    return " | ".join(parts) or "No strong signals."


def render_console(analyses: list[dict], llm_used: bool, console: Console | None = None) -> None:
    console = console or Console()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    mode = "rules + Claude" if llm_used else "rules-only"
    console.print(
        Panel.fit(
            f"[bold]US Stock Analysis[/bold]  •  {now}  •  mode: {mode}  •  "
            f"{len(analyses)} stocks",
            border_style="cyan",
        )
    )

    table = Table(show_lines=False, header_style="bold")
    table.add_column("#", justify="right", style="dim")
    table.add_column("Ticker", style="bold")
    table.add_column("Price", justify="right")
    table.add_column("Signal")
    table.add_column("Score", justify="right")
    table.add_column("Target", justify="right")
    table.add_column("Upside", justify="right")
    table.add_column("RSI", justify="right")
    table.add_column("P/E", justify="right")
    table.add_column("News")

    for i, a in enumerate(analyses, 1):
        sig = a["signal"]
        style = _SIGNAL_STYLE.get(sig["label"], "white")
        upside = sig.get("upside_pct")
        upside_str = _fmt(upside, "{:+.1f}%")
        upside_style = "green" if (upside or 0) > 0 else "red" if (upside or 0) < 0 else "white"
        sent = sig.get("news_sentiment", "")
        table.add_row(
            str(i),
            a["ticker"],
            _fmt(a.get("price")),
            f"[{style}]{sig['label']}[/{style}]",
            _fmt(sig["score"], "{:.0f}"),
            _fmt(sig.get("expected_price")),
            f"[{upside_style}]{upside_str}[/{upside_style}]",
            _fmt(a["features"].get("rsi"), "{:.0f}"),
            _fmt(a["fundamentals"].get("trailingPE"), "{:.1f}"),
            sent or "—",
        )
    console.print(table)

    # Detail for the strongest buys and sells.
    buys = [a for a in analyses if a["signal"]["label"] in ("STRONG BUY", "BUY")][:5]
    sells = [a for a in analyses if a["signal"]["label"] in ("STRONG SELL", "SELL")][-5:]

    if buys:
        console.print("\n[bold green]Top Buy Ideas[/bold green]")
        for a in buys:
            _print_detail(console, a)
    if sells:
        console.print("\n[bold red]Top Sell / Avoid[/bold red]")
        for a in sells:
            _print_detail(console, a)

    console.print(
        "\n[dim]Informational analysis only — not financial advice. "
        "Signals are rule-based; verify before trading.[/dim]"
    )


def _print_detail(console: Console, a: dict) -> None:
    sig = a["signal"]
    style = _SIGNAL_STYLE.get(sig["label"], "white")
    header = (
        f"[bold]{a['ticker']}[/bold] — {a.get('name')}  "
        f"[{style}]{sig['label']}[/{style}] (score {sig['score']:.0f})"
    )
    lines = [header, _reason_text(a)]
    if sig.get("expected_price"):
        lines.append(
            f"Expected price: {sig['expected_price']:.2f} "
            f"(upside {_fmt(sig.get('upside_pct'), '{:+.1f}%')})"
        )
    news = a.get("news", [])
    if news:
        lines.append("Recent news:")
        for n in news[:3]:
            date = f"[{n['date']}] " if n.get("date") else ""
            lines.append(f"  • {date}{n['title']}")
    console.print(Panel("\n".join(lines), border_style=style.split()[-1]))


def to_markdown(analyses: list[dict], llm_used: bool) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    mode = "rules + Claude" if llm_used else "rules-only"
    out = [
        f"# US Stock Analysis — {now}",
        "",
        f"_Mode: {mode} • {len(analyses)} stocks • Informational only, not financial advice._",
        "",
        "| # | Ticker | Price | Signal | Score | Target | Upside | RSI | P/E | Sentiment |",
        "|---|--------|------:|--------|------:|-------:|-------:|----:|----:|-----------|",
    ]
    for i, a in enumerate(analyses, 1):
        sig = a["signal"]
        out.append(
            "| {i} | {t} | {p} | {s} | {sc} | {tgt} | {up} | {rsi} | {pe} | {sent} |".format(
                i=i,
                t=a["ticker"],
                p=_fmt(a.get("price")),
                s=sig["label"],
                sc=_fmt(sig["score"], "{:.0f}"),
                tgt=_fmt(sig.get("expected_price")),
                up=_fmt(sig.get("upside_pct"), "{:+.1f}%"),
                rsi=_fmt(a["features"].get("rsi"), "{:.0f}"),
                pe=_fmt(a["fundamentals"].get("trailingPE"), "{:.1f}"),
                sent=sig.get("news_sentiment", "—") or "—",
            )
        )

    out.append("\n## Details\n")
    for a in analyses:
        sig = a["signal"]
        out.append(f"### {a['ticker']} — {a.get('name')} ({sig['label']}, score {sig['score']:.0f})")
        out.append("")
        out.append(_reason_text(a))
        if sig.get("expected_price"):
            out.append(
                f"\n**Expected price:** {sig['expected_price']:.2f} "
                f"(upside {_fmt(sig.get('upside_pct'), '{:+.1f}%')})"
            )
        news = a.get("news", [])
        if news:
            out.append("\n**Recent news:**")
            for n in news[:3]:
                date = f"{n['date']} — " if n.get("date") else ""
                link = n.get("link")
                title = f"[{n['title']}]({link})" if link else n["title"]
                out.append(f"- {date}{title}")
        out.append("")
    return "\n".join(out)


def to_json(analyses: list[dict]) -> str:
    return json.dumps(analyses, indent=2, default=str)
