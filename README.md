# Pulse Radar

A cloud-native data engineering and AI intelligence platform for scheduled signal monitoring, governed BigQuery/dbt analytics, semantic deduplication, Hybrid RAG, and MCP-powered research workflows.

## Architecture (Phase 1 — Live on GCP)

```mermaid
flowchart TB
    Sched["Cloud Scheduler (07:00 JST Tue-Sat)"] --> Job["Cloud Run Job (Docker + uv)<br/>Least-Privilege SA"]
    CI["GitHub Actions CI/CD<br/>(Ruff + dbt parse -> Keyless WIF Deploy)"] -.->|"Auto-deploy on main"| Job

    subgraph Ingestion["1. Daily Ingestion"]
        Job --> Prices["yfinance (50 US AI/Tech/Gaming stocks)"]
        Job --> News["Yahoo Finance + Google News RSS"]
    end

    subgraph Warehouse["2. BigQuery + dbt Foundation"]
        Prices --> RawP["raw.raw_stock_prices"] --> StgP["stg_stock_prices (dedup)"] --> FctP["fct_stock_daily_metrics<br/>(partitioned/clustered, alpha, 20d Z-score)"]
        News --> RawN["raw.raw_news"] --> StgN["stg_news (SHA256 news_id)"]
        StgN -->|"Incremental 768-dim<br/>Vertex AI gemini-embedding-001"| Emb["raw.news_embeddings"]
        StgN & Emb --> MartN["mart_news_deduped<br/>(ML.DISTANCE cosine >= 0.90, buzz count)"]
    end

    subgraph AI["3. Governed MCP + Agent + Eval"]
        FctP & MartN --> Anom["Deterministic Anomaly Screening (0 tokens)"]
        FctP & MartN --> MCP["Governed MCP Server (4 read-only tools)<br/>Hybrid Search: BigQuery Vector + BM25 + RRF"]
        MCP -->|"MCP stdio / HTTP"| Agent["Vertex AI Gemini Research Agent<br/>(Pydantic Structured Output + HITL + Cost Audit)"]
        Agent --> Eval["Golden Eval Suite (6/6 PASS, 100% tool accuracy)"]
    end
```

## Key Engineering Highlights

- **Governed Data Foundation**: Layered `raw -> staging -> marts` in **BigQuery** with **`dbt-bigquery`**, daily partitioning, clustering, deterministic SHA256 surrogate keys, and 21 automated `dbt test` gates.
- **Cost-Controlled Incremental Embeddings & Semantic Deduplication**: Only newly ingested `news_id` rows are embedded via **Vertex AI `gemini-embedding-001` (768-dim Matryoshka)** with batch checkpointing and fail-fast vs. exponential backoff error handling; near-duplicate news across outlets are clustered in BigQuery SQL (`ML.DISTANCE(..., 'COSINE') >= 0.90`) while preserving `related_article_count` buzz signals.
- **Governed MCP Server + Hybrid RAG**: Exposes 4 parameterized, read-only tools over `radar_marts.*` (zero arbitrary SQL), enforcing allowlist/range guardrails, `as_of_date` freshness tags, and Hybrid Retrieval (BigQuery vector cosine + BM25 + RRF).
- **Async MCP Agent + Deterministic Golden Eval**: True async Gemini client (`genai.aio`, cutting concurrent eval latency 4.3x from 72.8s to 16.8s), Pydantic structured outputs with `requires_human_review` HITL flagging, full token/latency/cost observability, and a 6-case deterministic Golden Eval suite (`6/6 PASS`, `100%` tool selection accuracy, ~\$0.0065/run).
- **Serverless Production CI/CD**: Containerized with multi-layer cached `Dockerfile`, deployed to **Cloud Run Jobs + Cloud Scheduler** (~0.05 USD/mo) using least-privilege Service Accounts and **keyless GitHub Actions WIF (OIDC)** auto-deployment.

## Roadmap

- **Phase 1 (Complete)** — US Tech/AI/Gaming Equities & News Radar (`BigQuery + dbt + Cloud Run Jobs + MCP + Eval`)
- **Phase 2 (Planned)** — Japan Live & Concert Radar (playlist artist normalization, RSS/Search extraction, idempotent alerts)
- **Phase 3 (Planned)** — Universal Keyword & Topic Signal Radar (arbitrary user watchlists across multi-source feeds)

## Quickstart

```bash
cp .env.example .env
# Set GCP_PROJECT_ID in .env

gcloud auth application-default login
uv sync

make pipeline   # Run full incremental prices + news + dbt + Vertex AI embedding pipeline
make anomalies  # Screen recent trading days for statistical anomalies (0 tokens)
make eval       # Run 6-case Golden Eval suite over real MCP stdio + BigQuery + Vertex AI
uv run python src/research_agent.py "How did NVDA perform over the last 7 days, and what are the main catalysts?"
```
