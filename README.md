# Pulse Radar

Scheduled market & news monitoring pipeline built on BigQuery, dbt, Vertex AI, and MCP.

## Overview

Pulse Radar ingests daily price data and financial news for a tracked universe of 50 US equities, transforms and deduplicates the data in BigQuery with dbt, screens for statistical price/volume anomalies, and exposes read-only query and news-search tools over MCP for a Gemini research agent.

```mermaid
flowchart LR
    Sources["yfinance & News RSS"] --> BQRaw["BigQuery (raw)"]
    BQRaw --> dbt["dbt (staging -> marts)"]
    BQRaw --> Embed["Vertex AI Embeddings"]
    Embed --> dbt
    dbt --> Anom["Anomaly Screening"]
    dbt --> MCP["MCP Server (4 tools)"]
    MCP --> Agent["Gemini Research Agent"]
```

## Project Structure

```text
.
├── src/
│   ├── api.py                    # FastAPI server exposing BigQuery marts, SPA & SSE MCP chat
│   ├── fetch_prices.py           # Download daily OHLCV for 50 tickers via yfinance
│   ├── load_to_bigquery.py       # Append raw prices to BigQuery
│   ├── fetch_news.py             # Fetch recent news from Yahoo Finance & Google News RSS
│   ├── load_news_to_bigquery.py  # Append raw news to BigQuery
│   ├── embed_news.py             # Incrementally embed new articles via Vertex AI
│   ├── detect_anomalies.py       # Screen recent trading days by 20d Z-score & volume ratio
│   ├── run_daily_pipeline.py     # Daily batch orchestrator (Cloud Run Jobs entrypoint)
│   ├── mcp_server.py             # Read-only MCP server (stdio / streamable-http)
│   ├── research_agent.py         # Async MCP client + Gemini structured research brief
│   └── eval_agent.py             # Automated evaluation script for agent & tool behavior
├── dbt_project/
│   └── models/
│       ├── staging/              # stg_stock_prices, stg_news
│       └── marts/                # fct_stock_daily_metrics, mart_news_deduped
├── frontend/                     # React + Vite + Tailwind + ECharts web dashboard
├── .github/workflows/            # CI (ruff + dbt parse) and Cloud Run Job / Web deployment
├── Dockerfile                    # Cloud Run Job image (daily pipeline)
├── Dockerfile.web                # Cloud Run Service image (React SPA + FastAPI)
├── cloudbuild.web.yaml
├── Makefile
└── pyproject.toml
```

## Setup

### Prerequisites
- Python 3.11+ and [`uv`](https://docs.astral.sh/uv/)
- Google Cloud CLI (`gcloud`) authenticated via Application Default Credentials
- A GCP project with BigQuery and Vertex AI APIs enabled

### Local Configuration

```bash
cp .env.example .env
# Set GCP_PROJECT_ID in .env

gcloud auth application-default login
uv sync
```

## Usage

```bash
# Run the full daily pipeline (5d incremental prices + news + dbt + embeddings + anomalies)
make pipeline

# Run individual steps
make load        # Fetch & load 2y historical prices
make load-news   # Fetch & load recent news
make embed       # Embed unembedded news rows
make dbt-run     # Build staging views and mart tables
make dbt-test    # Run dbt schema & uniqueness tests
make anomalies   # Print recent statistical anomalies

# Query via the MCP research agent
uv run python src/research_agent.py "How did NVDA perform over the last 7 days, and what are the main news catalysts?"

# Run the MCP server directly (stdio by default; supports --transport streamable-http)
make mcp

# Run the evaluation suite
make eval

# Build frontend & run the web dashboard locally (http://127.0.0.1:8080)
make frontend-build
make web
```

## MCP Tools

| Tool | Description |
| :--- | :--- |
| `get_stock_performance(ticker, days=7)` | Price series, period return, excess return vs. SPY, 20d Z-score, and volume ratio |
| `get_recent_anomalies(days=5)` | Tickers triggering statistical return Z-score or volume spike rules |
| `compare_sector_peers(ticker)` | Latest 1d and 5d performance across all tracked peers in the same sector |
| `search_stock_news(ticker, query, days=7, top_k=5)` | Hybrid search (BigQuery cosine similarity + BM25 via RRF) over deduplicated news |

## Deployment

- **Scheduled pipeline**: Packaged with `Dockerfile` and deployed as a **Cloud Run Job** (`pulse-radar-daily`), triggered daily after US market close via **Cloud Scheduler**.
- **Web dashboard**: Packaged with `Dockerfile.web` (multi-stage Node + Python build) and deployed as a **Cloud Run Service** (`pulse-radar-web`, scale-to-zero).
- **CI / CD**: Pull requests and pushes run `ruff` and `dbt parse` (`.github/workflows/ci.yml`); pushes to `main` touching pipeline or web code automatically build and update Cloud Run via GitHub Actions OIDC (`.github/workflows/deploy.yml`, `.github/workflows/deploy-web.yml`).

## Roadmap

- **Phase 1**: US equities & financial news pipeline, anomaly detection, and MCP research agent *(current)*
- **Phase 2**: Japan live event & concert monitoring (playlist sync, RSS/search ingestion, alerts)
- **Phase 3**: General-purpose keyword & topic monitoring across arbitrary user watchlists
