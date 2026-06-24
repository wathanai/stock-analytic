# stock-analytic

A command-line app that analyzes the **top 50 US stocks** and surfaces
**buy / sell / hold signals** with reasons and an expected 12-month price.
Designed to be run repeatedly — several times a day or once daily.

It combines:

- **Price & history** — daily OHLCV from Yahoo Finance (via `yfinance`).
- **Technical trend** — moving averages (20/50/200), RSI, MACD, Bollinger
  position, momentum, 52-week range, volume.
- **Statistics / fundamentals** — P/E (trailing & forward), PEG, ROE, profit
  margin, earnings & revenue growth, debt/equity, analyst price targets.
- **News** — recent headlines per ticker, plus the **full article text** of the
  top stories (extracted with `trafilatura`, falling back to a lightweight
  scrape). News sentiment is a **scored input that moves the signal**, not just
  a footnote:
  - *Rules-only mode* scores sentiment with a finance keyword lexicon.
  - *Hybrid mode* has Claude read the article excerpts and return a numeric
    sentiment, then the (pure) scorer re-runs so the news actually shifts the
    label and price target.
- **Signals** — a transparent rules-based score (-100…+100) maps to
  `STRONG BUY → STRONG SELL`. The label is always deterministic and explainable.
- **Claude reasoning (hybrid mode)** — when an `ANTHROPIC_API_KEY` is present,
  Claude synthesizes the factors + news into a concise rationale, judges news
  sentiment, and refines the expected price. Without a key the app still runs
  fully in rules-only mode.

> ⚠️ Informational analysis only — **not financial advice**. Verify before trading.

## Install

```bash
pip install -r requirements.txt
cp .env.example .env   # then add your ANTHROPIC_API_KEY (optional)
```

Python 3.10+ recommended.

## Usage

```bash
# Top 50 S&P 500 large caps, console report (hybrid if API key is set)
python main.py

# Save a timestamped markdown + json report under ./reports/
python main.py --save

# Nasdaq-100 preset, top 25
python main.py --universe nasdaq --top 25

# Your own watchlist
python main.py --tickers AAPL,MSFT,NVDA,TSLA,AMD

# Force rules-only (no Claude), markdown to stdout
python main.py --no-llm --format markdown
```

### Key options

| Flag | Default | Description |
|------|---------|-------------|
| `--universe {sp500,nasdaq}` | `sp500` | Preset universe, ranked live by market cap. |
| `--top N` | `50` | How many stocks to analyze. |
| `--tickers A,B,C` | – | Custom watchlist (overrides `--universe`). |
| `--period` | `1y` | History window for indicators (e.g. `6mo`, `2y`). |
| `--no-llm` | off | Skip Claude reasoning even if a key is set. |
| `--no-articles` | off | Use headlines only; skip fetching full article text. |
| `--max-articles N` | `3` | Article bodies to fetch per stock for news analysis. |
| `--format {console,markdown,json}` | `console` | Primary output. |
| `--save` | off | Also write markdown + json to `./reports/`. |
| `--workers N` | `8` | Parallel data-fetch threads. |

## Output

A ranked table (best score first) with price, signal, score, expected price,
upside %, RSI, P/E, and news sentiment — followed by detailed cards for the
top buy ideas and top sells, each with the reasoning and recent headlines.

## How the signal works

`signals.py` scores each stock additively across trend, momentum, valuation,
profitability, growth, **and news sentiment**. Every factor records the points
it contributed and a human-readable detail, so the "why" is never a black box.
News sentiment (in -1…+1) contributes up to ±`NEWS_WEIGHT` points (default 14).
The expected price
blends the analyst mean target (60%) with a score-implied move (40%), capped to
a ±25% 12-month band; in hybrid mode Claude may refine it.

Tune the weights and thresholds directly in `stockanalytic/signals.py`.

## Run it on a schedule

The CLI is stateless, so cron works well:

```cron
# Weekdays at 9:45 and 15:30 ET — save a report each run
45 9  * * 1-5  cd /path/to/stock-analytic && python main.py --save
30 15 * * 1-5  cd /path/to/stock-analytic && python main.py --save
```

## Project layout

```
stockanalytic/
  config.py       # env / .env settings (API key, model)
  universe.py     # pick & rank the stock universe
  data.py         # yfinance: history, fundamentals, news
  news.py         # full-article fetch + keyword sentiment
  indicators.py   # technical indicators (pure, unit-tested)
  signals.py      # rules-based scoring (incl. news) -> buy/sell label + target
  llm.py          # Claude enrichment (reasons, sentiment, target)
  analyze.py      # orchestration (threaded fetch + ranking)
  report.py       # rich console + markdown + json rendering
  cli.py          # argparse entrypoint
main.py           # python main.py
tests/            # indicator + signal unit tests (no network)
```

## Tests

```bash
pip install pytest
pytest -q
```

The tests cover the indicator math and the signal scoring with synthetic data,
so they run offline.

## Notes & limitations

- Yahoo Finance is an unofficial data source; fields can be missing or delayed.
  The code degrades gracefully when a field or the network is unavailable.
- The "top 50 by market cap" is selected from a curated large-cap pool ranked
  live, avoiding hundreds of API calls. Edit the pool in `universe.py`.
- This tool does not place trades and does not constitute financial advice.
