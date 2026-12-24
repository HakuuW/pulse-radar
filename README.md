# Pulse Radar

A modular, cloud-native data pipeline and AI intelligence platform for scheduled signal monitoring, governed warehouse analytics, semantic retrieval, and MCP-powered Q&A.

## Roadmap

- **Phase 1 (In Progress) — US Tech & AI Equities Radar**:
  - Scheduled ingestion of 50 US AI/Tech/Gaming stocks + daily financial news into **BigQuery**.
  - Layered **`dbt-bigquery`** modeling (`raw -> staging -> marts`) with deduplication, daily partitioning, clustering, and automated data quality tests.
  - Deterministic anomaly screening (excess return vs. SPY, 20-day rolling Z-score, volume ratio) with alert notifications.
  - News cleaning, semantic deduplication, vector storage in BigQuery, and a governed **MCP Server** for structured KPI queries & Hybrid RAG Q&A.
- **Phase 2 (Planned) — Japan Live & Concert Radar**:
  - Playlist-driven artist entity normalization, RSS/Search live announcement extraction, and idempotent ticket alerts.
- **Phase 3 (Planned) — Universal Keyword & Topic Radar**:
  - User-defined keyword/topic watchlists across multi-source feeds with unified semantic deduplication, briefings, and evaluation gates.

## Current Architecture (Phase 1)

```text
yfinance (50 US Tech/AI/Gaming tickers)
   └──▶ BigQuery raw.raw_stock_prices (append-only)
           └──▶ dbt staging: radar_staging.stg_stock_prices (view, deduplicated & cleaned)
                   └──▶ dbt marts: radar_marts.fct_stock_daily_metrics
                        (partitioned by trade_date, clustered by sector/ticker;
                         daily_return, return_5d, excess_return_vs_spy,
                         return_zscore_20d, volume_ratio_20d)
```

## Quickstart

```bash
cp .env.example .env
# Edit .env with your GCP_PROJECT_ID

gcloud auth application-default login
uv sync

make load      # Fetch 2y daily OHLCV for 50 tickers -> BigQuery raw
make dbt-run   # Build staging view & partitioned/clustered mart table
make dbt-test  # Run dbt data quality checks
make lint      # Run ruff lint checks
```
