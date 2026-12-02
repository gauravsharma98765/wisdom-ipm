# WISDOM Intelligent Portfolio Manager (prototype)

This is ENAM's AI engineer assessment. It does three things:
- analyses 10 years of WISDOM's trades in Amber, DBL, Welspun and Zee;
- builds a rules-first portfolio manager based on WISDOM's investment principles;
- adds an LLM research layer whose every claim is checked against the source report.

| | |
|---|---|
| 🌐 **Live app** | https://wisdom-ipm.streamlit.app/ (no login; if it's asleep, click *"Yes, get this app back up"* and allow about 30 s) |
| 📖 **How to use it and what the strategies are** | [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) |
| 📝 **Findings, design and architecture** | [`docs/WRITEUP.md`](docs/WRITEUP.md) |

## Try the app (for the investment manager)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app/app.py          # opens http://localhost:8501
```

The six tabs are **Start here** (guided experiments), **Compare advisors** (five decision architectures: see their records and today's advice, then choose whose advice to follow for each stock), **Decision desk** (any quarter, full reasoning, your own view, approve or override), **Backtest lab** (every rule is a slider), **Investor insights** and **Architecture & trade-offs**.

You don't need WISDOM's data to try it. On first start the app downloads public prices and financials, about 15 seconds, and runs in *public mode*. With the trade data built by notebook 01, it also shows WISDOM's actual holdings and the broker-research evidence.

## Deploy (Railway)

The repo ships a `Dockerfile` and `railway.json`. The image contains **no WISDOM data**: on first start, the app downloads public prices and financials and runs in public mode.

1. Go to [railway.com](https://railway.com) → **New Project** → **Deploy from GitHub repo** → choose this repository.
2. Railway detects the `Dockerfile` automatically. No variables are needed; Railway sets `PORT`.
3. Open **Settings → Networking → Generate Domain** to get a public URL.

The first page load takes about 30 seconds while the data downloads; after that, pages load instantly. The same image runs anywhere Docker does, for example Render, Fly.io or Google Cloud Run.

## Repository layout
```
src/
  ingest.py              decrypt + parse the FIFO trade workbook, reconcile to its subtotals
  prices.py              daily prices (Yahoo Finance) for the stocks and indices
  fetch_fundamentals.py  annual financials and shareholding from Screener.in
  fundamentals.py        point-in-time fundamentals (only what was public on each date)
  eda.py                 performance, timing, sizing, holding and disposition metrics
  ipm/
    config.py            every threshold, each tied to a principle
    scoring.py           quality score, avoid-list gates, expected CAGR vs 25% hurdle (v1/v2)
    engine.py            BUY/ADD/HOLD/TRIM/EXIT with reasons and behavioural guardrails
    backtest.py          quarterly walk-forward backtest; with_thresholds() for sensitivity runs
    research.py          Claude extraction, quote verification, overlay rules
    explain.py           plain-English explanation of each decision, with a number check
    advisors.py          alternative advisors (Compounder, Index-Anchored, Momentum) for comparison
    recommend.py         today's recommendation for the current book
app/
  app.py                 Streamlit app: decision desk, backtest lab, insights, architecture
notebooks/
  01_trade_eda_and_scorecard.ipynb          Step 1: EDA, charts, investor scorecard (as of 14 Jan 2026)
  02_portfolio_manager_v1_v2.ipynb          Step 2: backtest, v1 vs v2, exit-multiple sweep
  03_research_overlay_and_recommendation.ipynb  Step 2: research evidence and today's call
docs/
  WRITEUP.md, VIDEO_SCRIPT.md
```

## Running it
Requirements:
- Python 3.11+
- `pdftotext` (poppler)
- the [Claude Code](https://claude.com/claude-code) CLI, logged in, for notebook 03 only. Cached results are reused, so re-runs make no LLM calls.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m ipykernel install --user --name wisdom-ipm --display-name "WISDOM IPM (.venv)"

cp .env.example .env        # fill in the Excel path, password and PDF folder (.env is git-ignored)
```

Open the notebooks in VS Code or Jupyter and choose the **WISDOM IPM (.venv)** kernel. Run them in order (01, then 02, then 03): 01 writes the trade ledger that 03 needs.

`src/settings.py` reads `.env`, so you don't need to set environment variables in a shell. On the first run the notebooks download prices and fundamentals. Every intermediate file goes to `<repo>/data/`, which is git-ignored. Notebook 02 takes several minutes because it runs about 10 backtests.

## Data handling
- No WISDOM data is in this repo. `.gitignore` blocks `.xlsx`, `.parquet` and price CSVs, and notebooks are committed without outputs.
- The trade ledger is never sent to the LLM; only broker research text is.
- All data downloaded for the assessment is to be deleted after review.
