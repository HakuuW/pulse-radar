"""Governed MCP Server exposing read-only BigQuery marts & Hybrid RAG news search.

Governance & Security Guardrails:
1. No arbitrary SQL execution: all queries are parameterized against dbt `radar_marts.*`.
2. Strict input bounds: `days` clamped to 1..90, `top_k` clamped to 1..10, ticker allowlist.
3. Freshness transparency: every structured response includes `as_of_date`.
4. Hybrid RAG: deterministic BigQuery metadata filter (ticker + date + is_canonical=TRUE)
   followed by BigQuery 768-dim cosine similarity + BM25 lexical scoring fused via RRF.
"""

from __future__ import annotations

import argparse
import math
import os
import re
from typing import Annotated, Any

from dotenv import load_dotenv
from google import genai
from google.cloud import bigquery
from google.genai import types
from mcp.server.mcpserver import MCPServer
from pydantic import Field
from rank_bm25 import BM25Okapi

from detect_anomalies import detect_anomalies
from fetch_prices import SECTOR_TICKERS

load_dotenv()

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIM = 768
VERTEX_LOCATION = os.environ.get("GCP_VERTEX_LOCATION", "us-central1")
RRF_K = 60

TICKER_TO_SECTOR: dict[str, str] = {
    ticker: sector
    for sector, tickers in SECTOR_TICKERS.items()
    for ticker in tickers
}
ALLOWED_TICKERS: set[str] = set(TICKER_TO_SECTOR.keys())

mcp = MCPServer("pulse-radar")


def _get_project_id() -> str:
    pid = os.environ.get("GCP_PROJECT_ID")
    if not pid:
        raise RuntimeError("Missing GCP_PROJECT_ID environment variable.")
    return pid


def _validate_ticker(ticker: str) -> tuple[str | None, dict[str, Any] | None]:
    norm = ticker.strip().upper()
    if norm not in ALLOWED_TICKERS:
        return None, {
            "error": f"Ticker '{norm}' is not in the monitored 50-stock universe.",
            "available_sectors": list(SECTOR_TICKERS.keys()),
            "sample_tickers": sorted(ALLOWED_TICKERS)[:15],
        }
    return norm, None


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.lower())


def _embed_query(project_id: str, query: str) -> list[float]:
    client = genai.Client(vertexai=True, project=project_id, location=VERTEX_LOCATION)
    resp = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=[query],
        config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIM),
    )
    if not resp.embeddings or not resp.embeddings[0].values:
        raise RuntimeError("Empty embedding returned for query.")
    vec = list(resp.embeddings[0].values)
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


@mcp.tool()
def get_stock_performance(
    ticker: Annotated[str, Field(description="US stock ticker symbol, e.g. NVDA, MSFT, RBLX")],
    days: Annotated[
        int,
        Field(ge=1, le=90, description="Calendar days lookback window (1..90, default 7)"),
    ] = 7,
) -> dict[str, Any]:
    """Get governed price performance, period return, alpha vs SPY, and volume ratio."""
    norm_ticker, err = _validate_ticker(ticker)
    if err or norm_ticker is None:
        return err or {"error": "Invalid ticker"}

    pid = _get_project_id()
    client = bigquery.Client(project=pid)
    table = f"`{pid}.radar_marts.fct_stock_daily_metrics`"

    query = f"""
        select
            trade_date,
            close_price,
            daily_return,
            return_5d,
            excess_return_vs_spy,
            return_zscore_20d,
            volume,
            volume_ratio_20d
        from {table}
        where ticker = @ticker
          and trade_date >= date_sub(
              (select max(trade_date) from {table} where ticker = @ticker),
              interval @days day
          )
        order by trade_date asc
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("ticker", "STRING", norm_ticker),
            bigquery.ScalarQueryParameter("days", "INT64", days),
        ]
    )
    rows = list(client.query(query, job_config=job_config).result())
    if not rows:
        return {"error": f"No price rows found for {norm_ticker}."}

    first, latest = rows[0], rows[-1]
    period_return = (
        round((latest.close_price - first.close_price) / first.close_price, 6)
        if first.close_price
        else None
    )

    return {
        "ticker": norm_ticker,
        "sector": TICKER_TO_SECTOR[norm_ticker],
        "as_of_date": latest.trade_date.isoformat(),
        "window_start_date": first.trade_date.isoformat(),
        "trading_days_in_window": len(rows),
        "start_close_usd": first.close_price,
        "latest_close_usd": latest.close_price,
        "period_return_pct": round(period_return * 100, 2) if period_return is not None else None,
        "latest_1d_return_pct": (
            round(latest.daily_return * 100, 2) if latest.daily_return is not None else None
        ),
        "latest_5d_return_pct": (
            round(latest.return_5d * 100, 2) if latest.return_5d is not None else None
        ),
        "latest_excess_return_vs_spy_pct": (
            round(latest.excess_return_vs_spy * 100, 2)
            if latest.excess_return_vs_spy is not None
            else None
        ),
        "latest_zscore_20d": latest.return_zscore_20d,
        "latest_volume_ratio_20d": latest.volume_ratio_20d,
        "daily_series": [
            {
                "date": r.trade_date.isoformat(),
                "close_usd": r.close_price,
                "daily_return_pct": (
                    round(r.daily_return * 100, 2) if r.daily_return is not None else None
                ),
                "volume_ratio_20d": r.volume_ratio_20d,
            }
            for r in rows
        ],
    }


@mcp.tool()
def get_recent_anomalies(
    days: Annotated[
        int,
        Field(ge=1, le=30, description="Most recent trading days to scan (1..30, default 5)"),
    ] = 5,
) -> dict[str, Any]:
    """Return deterministic stock anomaly alerts (|Z-score|>=2 or vol>=2x, |1d%|>=3%)."""
    latest_date, alerts = detect_anomalies(lookback_days=days)
    return {
        "as_of_date": latest_date.isoformat(),
        "trading_days_scanned": days,
        "anomaly_count": len(alerts),
        "anomalies": [
            {
                "trade_date": a.trade_date.isoformat(),
                "ticker": a.ticker,
                "sector": a.sector,
                "close_usd": a.close_price,
                "daily_return_pct": round(a.daily_return * 100, 2),
                "return_5d_pct": round(a.return_5d * 100, 2) if a.return_5d is not None else None,
                "excess_return_vs_spy_pct": (
                    round(a.excess_return_vs_spy * 100, 2)
                    if a.excess_return_vs_spy is not None
                    else None
                ),
                "return_zscore_20d": a.return_zscore_20d,
                "volume_ratio_20d": a.volume_ratio_20d,
                "triggered_rules": a.triggered_rules,
            }
            for a in alerts
        ],
    }


@mcp.tool()
def compare_sector_peers(
    ticker: Annotated[str, Field(description="US stock ticker symbol, e.g. NVDA, RBLX")],
) -> dict[str, Any]:
    """Compare a stock's latest 1d & 5d performance against all peers in the same sector."""
    norm_ticker, err = _validate_ticker(ticker)
    if err or norm_ticker is None:
        return err or {"error": "Invalid ticker"}

    sector = TICKER_TO_SECTOR[norm_ticker]
    pid = _get_project_id()
    client = bigquery.Client(project=pid)
    table = f"`{pid}.radar_marts.fct_stock_daily_metrics`"

    query = f"""
        with latest_day as (
            select max(trade_date) as max_date
            from {table}
            where trade_date >= date_sub(current_date(), interval 14 day)
        )
        select
            f.trade_date,
            f.ticker,
            f.close_price,
            f.daily_return,
            f.return_5d,
            f.excess_return_vs_spy,
            f.return_zscore_20d
        from {table} f
        inner join latest_day d
            on f.trade_date = d.max_date
        where f.sector = @sector
        order by f.return_5d desc
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("sector", "STRING", sector)]
    )
    rows = list(client.query(query, job_config=job_config).result())
    if not rows:
        return {"error": f"No peer data found for sector '{sector}'."}

    return {
        "target_ticker": norm_ticker,
        "sector": sector,
        "as_of_date": rows[0].trade_date.isoformat(),
        "peers": [
            {
                "ticker": r.ticker,
                "close_usd": r.close_price,
                "daily_return_pct": (
                    round(r.daily_return * 100, 2) if r.daily_return is not None else None
                ),
                "return_5d_pct": round(r.return_5d * 100, 2) if r.return_5d is not None else None,
                "excess_return_vs_spy_pct": (
                    round(r.excess_return_vs_spy * 100, 2)
                    if r.excess_return_vs_spy is not None
                    else None
                ),
                "return_zscore_20d": r.return_zscore_20d,
            }
            for r in rows
        ],
    }


@mcp.tool()
def search_stock_news(
    ticker: Annotated[str, Field(description="US stock ticker symbol, e.g. NVDA, SONY, HOOD")],
    query: Annotated[
        str,
        Field(min_length=2, max_length=200, description="Search query, e.g. 'bullish catalyst'"),
    ],
    days: Annotated[
        int,
        Field(ge=1, le=90, description="Calendar days lookback window (1..90, default 7)"),
    ] = 7,
    top_k: Annotated[
        int,
        Field(ge=1, le=10, description="Max canonical news articles to return (1..10, default 5)"),
    ] = 5,
) -> dict[str, Any]:
    """Hybrid RAG search (Metadata Filter + BigQuery Vector Cosine + BM25 + RRF) over deduped news.

    Only returns canonical articles (`is_canonical = TRUE`) with citations and buzz counts.
    """
    norm_ticker, err = _validate_ticker(ticker)
    if err or norm_ticker is None:
        return err or {"error": "Invalid ticker"}

    pid = _get_project_id()
    query_vec = _embed_query(pid, f"[{norm_ticker}] {query}")

    client = bigquery.Client(project=pid)
    table = f"`{pid}.radar_marts.mart_news_deduped`"

    # Stage 1 (Metadata filter) + Stage 2a (BigQuery native 768-dim cosine similarity)
    sql = f"""
        select
            news_id,
            published_date,
            published_at,
            publisher,
            clean_title,
            summary,
            url,
            embed_text,
            related_article_count,
            round(1.0 - ml.distance(embedding, @query_vec, 'COSINE'), 4) as vector_sim
        from {table}
        where ticker = @ticker
          and is_canonical = true
          and published_date >= date_sub(current_date(), interval @days day)
        order by vector_sim desc
        limit 50
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("ticker", "STRING", norm_ticker),
            bigquery.ScalarQueryParameter("days", "INT64", days),
            bigquery.ArrayQueryParameter("query_vec", "FLOAT64", query_vec),
        ]
    )
    candidates = list(client.query(sql, job_config=job_config).result())
    if not candidates:
        return {
            "ticker": norm_ticker,
            "query": query,
            "days": days,
            "result_count": 0,
            "articles": [],
            "note": "No canonical news found in this date window. Do NOT fabricate catalysts.",
        }

    # Stage 2b (BM25 lexical scoring on filtered candidates)
    tokenized_docs = [_tokenize(c.embed_text) for c in candidates]
    bm25 = BM25Okapi(tokenized_docs)
    bm25_scores = bm25.get_scores(_tokenize(query))
    bm25_order = sorted(range(len(candidates)), key=lambda i: bm25_scores[i], reverse=True)
    bm25_ranks = {idx: rank + 1 for rank, idx in enumerate(bm25_order)}

    # Stage 3 (Reciprocal Rank Fusion combining BigQuery vector rank + BM25 rank)
    fused: list[dict[str, Any]] = []
    for vec_idx, c in enumerate(candidates):
        vec_rank = vec_idx + 1
        b_rank = bm25_ranks[vec_idx]
        rrf_score = (1.0 / (RRF_K + vec_rank)) + (1.0 / (RRF_K + b_rank))
        fused.append(
            {
                "news_id": c.news_id[:12],
                "published_date": c.published_date.isoformat(),
                "publisher": c.publisher,
                "title": c.clean_title,
                "summary": c.summary,
                "url": c.url,
                "related_article_count": c.related_article_count,
                "vector_sim": c.vector_sim,
                "bm25_rank": b_rank,
                "vector_rank": vec_rank,
                "rrf_score": round(rrf_score, 5),
            }
        )

    fused.sort(key=lambda x: x["rrf_score"], reverse=True)
    top_articles = fused[:top_k]

    return {
        "ticker": norm_ticker,
        "query": query,
        "days": days,
        "candidates_scanned": len(candidates),
        "result_count": len(top_articles),
        "articles": top_articles,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Pulse Radar governed MCP server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport mode (default: stdio).",
    )
    args = parser.parse_args()
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
