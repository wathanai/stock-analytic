"""Command-line entrypoint for the stock analysis app."""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from rich.console import Console

from . import report
from .analyze import analyze_universe
from .config import load_settings
from .universe import get_universe


def _parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="stock-analytic",
        description="Analyze top US stocks and surface buy/sell signals with reasons.",
    )
    p.add_argument(
        "--universe",
        choices=["sp500", "nasdaq"],
        default="sp500",
        help="Which preset universe to rank (default: sp500).",
    )
    p.add_argument("--top", type=int, default=50, help="Number of stocks (default: 50).")
    p.add_argument(
        "--tickers",
        help="Comma-separated custom watchlist; overrides --universe.",
    )
    p.add_argument(
        "--period", default="1y", help="History window for indicators (default: 1y)."
    )
    p.add_argument(
        "--no-llm",
        action="store_true",
        help="Disable Claude reasoning even if ANTHROPIC_API_KEY is set.",
    )
    p.add_argument(
        "--no-articles",
        action="store_true",
        help="Use headlines only; skip fetching full article text.",
    )
    p.add_argument(
        "--max-articles",
        type=int,
        default=3,
        help="Article bodies to fetch per stock for news analysis (default: 3).",
    )
    p.add_argument(
        "--format",
        choices=["console", "markdown", "json"],
        default="console",
        help="Primary output format (default: console).",
    )
    p.add_argument(
        "--save",
        action="store_true",
        help="Also save a timestamped markdown + json report to ./reports/.",
    )
    p.add_argument("--workers", type=int, default=8, help="Parallel fetch workers.")
    p.add_argument("-v", "--verbose", action="store_true", help="Verbose logging.")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv if argv is not None else sys.argv[1:])
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    console = Console()
    settings = load_settings()
    use_llm = settings.llm_enabled and not args.no_llm

    custom = args.tickers.split(",") if args.tickers else None
    with console.status("[cyan]Selecting universe…[/cyan]"):
        tickers = get_universe(args.universe, top_n=args.top, custom=custom)

    if not tickers:
        console.print("[red]No tickers selected.[/red]")
        return 1

    if not use_llm:
        reason = "no ANTHROPIC_API_KEY" if not settings.llm_enabled else "--no-llm"
        console.print(f"[dim]Running in rules-only mode ({reason}).[/dim]")

    done = {"n": 0}

    with console.status(
        f"[cyan]Analyzing {len(tickers)} stocks…[/cyan]", spinner="dots"
    ) as status:

        def progress_status(ticker: str) -> None:
            done["n"] += 1
            status.update(
                f"[cyan]Analyzing {len(tickers)} stocks… "
                f"{done['n']}/{len(tickers)} ({ticker})[/cyan]"
            )

        analyses = analyze_universe(
            tickers,
            settings,
            period=args.period,
            max_workers=args.workers,
            use_llm=use_llm,
            fetch_articles=not args.no_articles,
            max_articles=args.max_articles,
            progress=progress_status,
        )

    if not analyses:
        console.print(
            "[red]No data returned. Check network access to Yahoo Finance.[/red]"
        )
        return 1

    if args.format == "json":
        console.print_json(report.to_json(analyses))
    elif args.format == "markdown":
        console.print(report.to_markdown(analyses, use_llm))
    else:
        report.render_console(analyses, use_llm, console=console)

    if args.save:
        out_dir = Path("reports")
        out_dir.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        (out_dir / f"report_{stamp}.md").write_text(
            report.to_markdown(analyses, use_llm)
        )
        (out_dir / f"report_{stamp}.json").write_text(report.to_json(analyses))
        console.print(f"[green]Saved report to reports/report_{stamp}.(md|json)[/green]")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
