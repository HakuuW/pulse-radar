"""FastAPI backend serving BigQuery marts, stock details, and SSE MCP Research Agent."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from google.cloud import bigquery
from google.genai import types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, Field

# Ensure sibling modules in src/ can be imported regardless of working directory
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from detect_anomalies import detect_anomalies  # noqa: E402
from fetch_prices import SECTOR_TICKERS  # noqa: E402
from research_agent import (  # noqa: E402
    INPUT_COST_PER_1M,
    MAX_TOOL_ROUNDS,
    MCP_SERVER_SCRIPT,
    MODEL_NAME,
    OUTPUT_COST_PER_1M,
    SYSTEM_INSTRUCTION,
    VERTEX_LOCATION,
    ResearchBrief,
    _mcp_tools_to_gemini_tool,
)

load_dotenv()

SECTOR_LABELS: dict[str, str] = {
    "ai_semis": "AI & Semiconductors",
    "cloud_mega": "Cloud & Mega-Cap",
    "ai_data_saas": "AI Data & SaaS",
    "gaming_media": "Gaming & Media",
    "consumer_fintech": "Consumer & Fintech",
    "benchmark_etf": "Benchmark ETFs",
}

TICKER_TO_SECTOR: dict[str, str] = {
    ticker: sector
    for sector, tickers in SECTOR_TICKERS.items()
    for ticker in tickers
}
ALLOWED_TICKERS: set[str] = set(TICKER_TO_SECTOR.keys())

CACHE_TTL_SECONDS = 300
_cache: dict[str, tuple[float, Any]] = {}

app = FastAPI(title="Pulse Radar API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _get_project_id() -> str:
    pid = os.environ.get("GCP_PROJECT_ID")
    if not pid:
        raise RuntimeError("Missing GCP_PROJECT_ID environment variable.")
    return pid


def _cache_get(key: str) -> Any | None:
    item = _cache.get(key)
    if not item:
        return None
    ts, value = item
    if time.monotonic() - ts > CACHE_TTL_SECONDS:
        _cache.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any) -> None:
    _cache[key] = (time.monotonic(), value)


def _fetch_overview_sync(anomaly_days: int) -> dict[str, Any]:
    pid = _get_project_id()
    client = bigquery.Client(project=pid)
    metrics_table = f"`{pid}.radar_marts.fct_stock_daily_metrics`"
    news_table = f"`{pid}.radar_marts.mart_news_deduped`"

    # 1. Latest daily snapshot across all tracked stocks
    stocks_sql = f"""
        with latest_day as (
            select max(trade_date) as max_date
            from {metrics_table}
            where trade_date >= date_sub(current_date(), interval 14 day)
        )
        select
            f.trade_date,
            f.ticker,
            f.sector,
            f.close_price,
            f.daily_return,
            f.return_5d,
            f.excess_return_vs_spy,
            f.return_zscore_20d,
            f.volume,
            f.volume_ratio_20d
        from {metrics_table} f
        inner join latest_day d
            on f.trade_date = d.max_date
        order by f.ticker asc
    """
    stock_rows = list(client.query(stocks_sql).result())
    if not stock_rows:
        raise RuntimeError("No stock rows found in radar_marts.fct_stock_daily_metrics.")

    as_of_date = stock_rows[0].trade_date.isoformat()

    # 2. Deterministic anomaly screening over the recent trading window
    _, alerts = detect_anomalies(lookback_days=anomaly_days)
    anomaly_by_ticker: dict[str, dict[str, Any]] = {}
    anomalies_payload: list[dict[str, Any]] = []
    for a in alerts:
        item = {
            "trade_date": a.trade_date.isoformat(),
            "ticker": a.ticker,
            "sector": a.sector,
            "sector_label": SECTOR_LABELS.get(a.sector, a.sector),
            "close_usd": round(float(a.close_price), 2),
            "daily_return_pct": round(float(a.daily_return) * 100, 2),
            "return_5d_pct": round(float(a.return_5d) * 100, 2)
            if a.return_5d is not None
            else None,
            "excess_return_vs_spy_pct": round(float(a.excess_return_vs_spy) * 100, 2)
            if a.excess_return_vs_spy is not None
            else None,
            "return_zscore_20d": round(float(a.return_zscore_20d), 2)
            if a.return_zscore_20d is not None
            else None,
            "volume_ratio_20d": round(float(a.volume_ratio_20d), 2)
            if a.volume_ratio_20d is not None
            else None,
            "triggered_rules": a.triggered_rules,
        }
        anomalies_payload.append(item)
        if a.ticker not in anomaly_by_ticker:
            anomaly_by_ticker[a.ticker] = item

    # 3. Canonical news volume stats (7-day window + per-ticker counts)
    news_sql = f"""
        select
            ticker,
            countif(is_canonical) as canonical_7d,
            count(*) as total_7d
        from {news_table}
        where published_date >= date_sub(current_date(), interval 7 day)
        group by ticker
    """
    news_rows = list(client.query(news_sql).result())
    news_count_by_ticker = {r.ticker: int(r.canonical_7d) for r in news_rows}
    canonical_news_7d = sum(int(r.canonical_7d) for r in news_rows)
    total_news_7d = sum(int(r.total_7d) for r in news_rows)

    stocks_payload: list[dict[str, Any]] = []
    sector_buckets: dict[str, list[dict[str, Any]]] = {}

    for r in stock_rows:
        daily_pct = round(float(r.daily_return) * 100, 2) if r.daily_return is not None else 0.0
        ret_5d_pct = round(float(r.return_5d) * 100, 2) if r.return_5d is not None else 0.0
        excess_pct = (
            round(float(r.excess_return_vs_spy) * 100, 2)
            if r.excess_return_vs_spy is not None
            else 0.0
        )
        zscore = round(float(r.return_zscore_20d), 2) if r.return_zscore_20d is not None else 0.0
        vol_ratio = (
            round(float(r.volume_ratio_20d), 2) if r.volume_ratio_20d is not None else 1.0
        )
        anom = anomaly_by_ticker.get(r.ticker)
        stock_item = {
            "ticker": r.ticker,
            "sector": r.sector,
            "sector_label": SECTOR_LABELS.get(r.sector, r.sector),
            "trade_date": r.trade_date.isoformat(),
            "close_usd": round(float(r.close_price), 2),
            "daily_return_pct": daily_pct,
            "return_5d_pct": ret_5d_pct,
            "excess_return_vs_spy_pct": excess_pct,
            "return_zscore_20d": zscore,
            "volume": int(r.volume) if r.volume is not None else 0,
            "volume_ratio_20d": vol_ratio,
            "is_anomaly": anom is not None,
            "anomaly_date": anom["trade_date"] if anom else None,
            "triggered_rules": anom["triggered_rules"] if anom else [],
            "news_count_7d": news_count_by_ticker.get(r.ticker, 0),
        }
        stocks_payload.append(stock_item)
        sector_buckets.setdefault(r.sector, []).append(stock_item)

    # 4. Sector performance summary
    sector_summary: list[dict[str, Any]] = []
    for sector, items in sector_buckets.items():
        avg_1d = round(sum(x["daily_return_pct"] for x in items) / len(items), 2)
        avg_5d = round(sum(x["return_5d_pct"] for x in items) / len(items), 2)
        anom_cnt = sum(1 for x in items if x["is_anomaly"])
        top_stock = max(items, key=lambda x: x["return_5d_pct"])
        sector_summary.append(
            {
                "sector": sector,
                "label": SECTOR_LABELS.get(sector, sector),
                "count": len(items),
                "avg_daily_return_pct": avg_1d,
                "avg_return_5d_pct": avg_5d,
                "anomaly_count": anom_cnt,
                "top_ticker": top_stock["ticker"],
                "top_ticker_5d_pct": top_stock["return_5d_pct"],
            }
        )
    sector_summary.sort(key=lambda s: s["avg_return_5d_pct"], reverse=True)

    # Sort default table view: anomalies first, then absolute 1D move desc
    stocks_payload.sort(
        key=lambda x: (0 if x["is_anomaly"] else 1, -abs(x["daily_return_pct"]))
    )

    leading_sector = sector_summary[0] if sector_summary else None
    spy_row = next((x for x in stocks_payload if x["ticker"] == "SPY"), None)
    dedup_rate_pct = (
        round((1 - canonical_news_7d / total_news_7d) * 100, 1) if total_news_7d > 0 else 0.0
    )

    return {
        "as_of_date": as_of_date,
        "anomaly_days": anomaly_days,
        "kpis": {
            "tracked_tickers": len(stocks_payload),
            "sector_count": len(sector_summary),
            "anomaly_alert_count": len(anomalies_payload),
            "unique_anomaly_tickers": len(anomaly_by_ticker),
            "leading_sector_key": leading_sector["sector"] if leading_sector else None,
            "leading_sector_label": leading_sector["label"] if leading_sector else "N/A",
            "leading_sector_5d_pct": leading_sector["avg_return_5d_pct"]
            if leading_sector
            else 0.0,
            "spy_5d_pct": spy_row["return_5d_pct"] if spy_row else 0.0,
            "canonical_news_7d": canonical_news_7d,
            "total_news_7d": total_news_7d,
            "dedup_rate_pct": dedup_rate_pct,
        },
        "sector_summary": sector_summary,
        "anomalies": anomalies_payload,
        "stocks": stocks_payload,
        "sectors": [
            {"key": k, "label": SECTOR_LABELS.get(k, k)} for k in SECTOR_TICKERS
        ],
    }


def _fetch_stock_detail_sync(ticker: str, days: int) -> dict[str, Any]:
    norm_ticker = ticker.strip().upper()
    if norm_ticker not in ALLOWED_TICKERS:
        raise HTTPException(
            status_code=400,
            detail=f"Ticker '{norm_ticker}' is not in the monitored 50-stock universe.",
        )

    sector = TICKER_TO_SECTOR[norm_ticker]
    pid = _get_project_id()
    client = bigquery.Client(project=pid)
    metrics_table = f"`{pid}.radar_marts.fct_stock_daily_metrics`"
    news_table = f"`{pid}.radar_marts.mart_news_deduped`"

    # 1. Price series for target ticker + SPY benchmark for comparison
    series_sql = f"""
        with anchor as (
            select max(trade_date) as max_date
            from {metrics_table}
            where ticker = @ticker
        )
        select
            t.trade_date,
            t.close_price,
            t.daily_return,
            t.return_5d,
            t.excess_return_vs_spy,
            t.return_zscore_20d,
            t.volume,
            t.volume_ratio_20d,
            s.close_price as spy_close
        from {metrics_table} t
        cross join anchor a
        left join {metrics_table} s
            on s.ticker = 'SPY' and s.trade_date = t.trade_date
        where t.ticker = @ticker
          and t.trade_date >= date_sub(a.max_date, interval @days day)
        order by t.trade_date asc
    """
    series_cfg = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("ticker", "STRING", norm_ticker),
            bigquery.ScalarQueryParameter("days", "INT64", days),
        ]
    )
    series_rows = list(client.query(series_sql, job_config=series_cfg).result())
    if not series_rows:
        raise HTTPException(status_code=404, detail=f"No price data for {norm_ticker}.")

    base_close = float(series_rows[0].close_price)
    base_spy = float(series_rows[0].spy_close) if series_rows[0].spy_close else None

    series_payload: list[dict[str, Any]] = []
    for r in series_rows:
        close_val = float(r.close_price)
        cum_ret = round(((close_val / base_close) - 1.0) * 100, 2) if base_close else 0.0
        spy_ret = (
            round(((float(r.spy_close) / base_spy) - 1.0) * 100, 2)
            if (r.spy_close and base_spy)
            else None
        )
        series_payload.append(
            {
                "date": r.trade_date.isoformat(),
                "close_usd": round(close_val, 2),
                "daily_return_pct": round(float(r.daily_return) * 100, 2)
                if r.daily_return is not None
                else 0.0,
                "cum_return_pct": cum_ret,
                "spy_cum_return_pct": spy_ret,
                "volume": int(r.volume) if r.volume is not None else 0,
                "volume_ratio_20d": round(float(r.volume_ratio_20d), 2)
                if r.volume_ratio_20d is not None
                else 1.0,
                "return_zscore_20d": round(float(r.return_zscore_20d), 2)
                if r.return_zscore_20d is not None
                else 0.0,
            }
        )

    latest = series_rows[-1]
    period_return_pct = series_payload[-1]["cum_return_pct"]

    # 2. Sector peers snapshot
    peers_sql = f"""
        with latest_day as (
            select max(trade_date) as max_date
            from {metrics_table}
            where trade_date >= date_sub(current_date(), interval 14 day)
        )
        select
            f.ticker,
            f.close_price,
            f.daily_return,
            f.return_5d,
            f.excess_return_vs_spy,
            f.return_zscore_20d
        from {metrics_table} f
        inner join latest_day d
            on f.trade_date = d.max_date
        where f.sector = @sector
        order by f.return_5d desc
    """
    peers_cfg = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("sector", "STRING", sector)]
    )
    peers_rows = list(client.query(peers_sql, job_config=peers_cfg).result())
    peers_payload = [
        {
            "ticker": r.ticker,
            "close_usd": round(float(r.close_price), 2),
            "daily_return_pct": round(float(r.daily_return) * 100, 2)
            if r.daily_return is not None
            else 0.0,
            "return_5d_pct": round(float(r.return_5d) * 100, 2)
            if r.return_5d is not None
            else 0.0,
            "excess_return_vs_spy_pct": round(float(r.excess_return_vs_spy) * 100, 2)
            if r.excess_return_vs_spy is not None
            else 0.0,
            "return_zscore_20d": round(float(r.return_zscore_20d), 2)
            if r.return_zscore_20d is not None
            else 0.0,
        }
        for r in peers_rows
    ]

    # 3. Canonical deduplicated news for this ticker (last 30 days)
    news_sql = f"""
        select
            news_id,
            published_date,
            published_at,
            publisher,
            clean_title,
            summary,
            url,
            related_article_count
        from {news_table}
        where ticker = @ticker
          and is_canonical = true
          and published_date >= date_sub(current_date(), interval 30 day)
        order by published_at desc
        limit 12
    """
    news_cfg = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("ticker", "STRING", norm_ticker)]
    )
    news_rows = list(client.query(news_sql, job_config=news_cfg).result())
    news_payload = [
        {
            "news_id": r.news_id[:12],
            "published_date": r.published_date.isoformat(),
            "publisher": r.publisher or "News",
            "title": r.clean_title,
            "summary": r.summary or "",
            "url": r.url,
            "related_article_count": int(r.related_article_count or 1),
        }
        for r in news_rows
    ]

    return {
        "ticker": norm_ticker,
        "sector": sector,
        "sector_label": SECTOR_LABELS.get(sector, sector),
        "as_of_date": latest.trade_date.isoformat(),
        "window_days": days,
        "summary": {
            "latest_close_usd": round(float(latest.close_price), 2),
            "period_return_pct": period_return_pct,
            "daily_return_pct": round(float(latest.daily_return) * 100, 2)
            if latest.daily_return is not None
            else 0.0,
            "return_5d_pct": round(float(latest.return_5d) * 100, 2)
            if latest.return_5d is not None
            else 0.0,
            "excess_return_vs_spy_pct": round(float(latest.excess_return_vs_spy) * 100, 2)
            if latest.excess_return_vs_spy is not None
            else 0.0,
            "return_zscore_20d": round(float(latest.return_zscore_20d), 2)
            if latest.return_zscore_20d is not None
            else 0.0,
            "volume_ratio_20d": round(float(latest.volume_ratio_20d), 2)
            if latest.volume_ratio_20d is not None
            else 1.0,
            "volume": int(latest.volume) if latest.volume is not None else 0,
        },
        "series": series_payload,
        "peers": peers_payload,
        "news": news_payload,
    }


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "project_configured": bool(os.environ.get("GCP_PROJECT_ID")),
    }


@app.get("/api/overview")
async def get_overview(
    anomaly_days: int = Query(default=5, ge=1, le=30),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    cache_key = f"overview:{anomaly_days}"
    if not refresh:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
    try:
        data = await asyncio.to_thread(_fetch_overview_sync, anomaly_days)
        _cache_set(cache_key, data)
        return data
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/stocks/{ticker}")
async def get_stock_detail(
    ticker: str,
    days: int = Query(default=30, ge=7, le=90),
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    norm = ticker.strip().upper()
    cache_key = f"stock:{norm}:{days}"
    if not refresh:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
    try:
        data = await asyncio.to_thread(_fetch_stock_detail_sync, norm, days)
        _cache_set(cache_key, data)
        return data
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default_factory=list)
    context_ticker: str | None = None


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _format_brief_markdown(
    brief: ResearchBrief,
    tool_names: list[str],
    latency_ms: int,
    est_cost_usd: float,
) -> str:
    lines: list[str] = [brief.answer_summary.strip()]

    if brief.key_metrics:
        lines.append("\n### Key Metrics")
        for m in brief.key_metrics:
            lines.append(f"- {m}")

    if brief.citations:
        lines.append("\n### News Citations")
        for c in brief.citations:
            if c.url:
                lines.append(f"- [{c.title}]({c.url}) (`{c.published_date}`)")
            else:
                lines.append(f"- {c.title} (`{c.published_date}`)")

    if brief.limitations:
        lines.append(f"\n> **Note:** {brief.limitations}")

    if brief.requires_human_review:
        lines.append(
            f"\n> **Human Review Flagged** — Confidence `{brief.confidence:.0%}`. "
            "Verify against primary filings or wider lookback before acting."
        )

    meta_parts: list[str] = []
    if brief.as_of_date:
        meta_parts.append(f"As of `{brief.as_of_date}`")
    if tool_names:
        meta_parts.append(f"Tools: `{', '.join(dict.fromkeys(tool_names))}`")
    meta_parts.append(f"{latency_ms / 1000:.1f}s · `${est_cost_usd:.4f}`")
    lines.append("\n---\n*" + " · ".join(meta_parts) + "*")
    return "\n".join(lines)


def _build_followups(
    mentioned_tickers: list[str],
    context_ticker: str | None,
    current_message: str = "",
) -> list[str]:
    tickers = list(dict.fromkeys([t for t in mentioned_tickers if t in ALLOWED_TICKERS]))
    if not tickers and context_ticker and context_ticker in ALLOWED_TICKERS:
        tickers = [context_ticker]

    if tickers:
        primary = tickers[0]
        candidates = [
            f"Compare {primary} against its sector peers over the last 5 days",
            f"Search recent news catalysts and risks for {primary} over the last 14 days",
            f"How did {primary} perform over the last 30 days versus SPY?",
            "Which other stocks triggered anomalies in the last 5 trading days?",
        ]
    else:
        candidates = [
            "Which stocks triggered anomalies in the last 5 trading days?",
            "How did NVDA perform over the last 7 days and what are the main news catalysts?",
            "Compare gaming_media sector peers and highlight the top mover",
            "Compare ai_semis sector peers over the last 5 days",
        ]
    norm_cur = current_message.strip().lower()
    return [c for c in candidates if c.strip().lower() != norm_cur][:3]


@app.post("/api/chat")
async def chat_stream(request: ChatRequest) -> StreamingResponse:
    """Stream live MCP tool reasoning (THOUGHT) and grounded Markdown (FINAL_RESPONSE)."""

    async def event_generator() -> AsyncGenerator[str, None]:
        started = time.monotonic()
        total_in_tokens = 0
        total_out_tokens = 0
        used_tools: list[str] = []
        mentioned_tickers: list[str] = []
        hit_round_cap = False

        try:
            project_id = _get_project_id()
            genai_client = genai.Client(
                vertexai=True, project=project_id, location=VERTEX_LOCATION
            )
            server_params = StdioServerParameters(
                command=sys.executable,
                args=[str(MCP_SERVER_SCRIPT)],
                env=os.environ.copy(),
            )

            yield _sse({"type": "THOUGHT", "content": "Connecting to Pulse Radar MCP server..."})

            async with (
                stdio_client(server_params) as (read_stream, write_stream),
                ClientSession(read_stream, write_stream) as session,
            ):
                await session.initialize()
                listed = await session.list_tools()
                gemini_tool = _mcp_tools_to_gemini_tool(listed.tools)
                yield _sse(
                    {
                        "type": "THOUGHT",
                        "content": f"Discovered {len(listed.tools)} governed MCP tools over stdio.",
                    }
                )

                # Build multi-turn conversation history
                contents: list[types.Content] = []
                for msg in request.history[-8:]:
                    text = msg.content.strip()
                    if not text:
                        continue
                    role = "user" if msg.role == "user" else "model"
                    contents.append(
                        types.Content(role=role, parts=[types.Part.from_text(text=text)])
                    )

                user_prompt = request.message.strip()
                if request.context_ticker and request.context_ticker.upper() in ALLOWED_TICKERS:
                    user_prompt = (
                        f"[Dashboard context: currently viewing {request.context_ticker.upper()}] "
                        f"{user_prompt}"
                    )
                contents.append(
                    types.Content(role="user", parts=[types.Part.from_text(text=user_prompt)])
                )

                # Bounded tool-calling loop
                for round_num in range(1, MAX_TOOL_ROUNDS + 1):
                    resp = await genai_client.aio.models.generate_content(
                        model=MODEL_NAME,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_INSTRUCTION,
                            tools=[gemini_tool],
                            temperature=0.1,
                            thinking_config=types.ThinkingConfig(thinking_budget=0),
                        ),
                    )
                    if resp.usage_metadata:
                        total_in_tokens += resp.usage_metadata.prompt_token_count or 0
                        total_out_tokens += resp.usage_metadata.candidates_token_count or 0

                    model_content = resp.candidates[0].content if resp.candidates else None
                    if model_content is not None:
                        contents.append(model_content)

                    fn_calls = resp.function_calls or []
                    if not fn_calls:
                        break

                    response_parts: list[types.Part] = []
                    for call in fn_calls:
                        tool_name = call.name or ""
                        tool_args = dict(call.args) if call.args else {}
                        used_tools.append(tool_name)
                        if isinstance(tool_args.get("ticker"), str):
                            mentioned_tickers.append(tool_args["ticker"].upper())

                        arg_str = ", ".join(f"{k}={v!r}" for k, v in tool_args.items())
                        yield _sse(
                            {
                                "type": "THOUGHT",
                                "content": f"Round {round_num}: Calling {tool_name}({arg_str})",
                            }
                        )

                        t0 = time.monotonic()
                        tool_res = await session.call_tool(tool_name, arguments=tool_args)
                        dt_ms = int((time.monotonic() - t0) * 1000)

                        raw_text = "\n".join(
                            block.text
                            for block in tool_res.content
                            if getattr(block, "text", None)
                        )
                        try:
                            payload: dict[str, Any] = json.loads(raw_text)
                        except json.JSONDecodeError:
                            payload = {"result": raw_text}

                        # Capture anomaly tickers for contextual follow-up suggestions
                        if tool_name == "get_recent_anomalies" and isinstance(
                            payload.get("anomalies"), list
                        ):
                            for a in payload["anomalies"][:3]:
                                if isinstance(a, dict) and isinstance(a.get("ticker"), str):
                                    mentioned_tickers.append(a["ticker"])

                        status_note = "error" if "error" in payload else f"done in {dt_ms}ms"
                        yield _sse(
                            {
                                "type": "THOUGHT",
                                "content": f"  -> {tool_name} {status_note}",
                            }
                        )
                        response_parts.append(
                            types.Part.from_function_response(name=tool_name, response=payload)
                        )

                    contents.append(types.Content(role="user", parts=response_parts))
                    if round_num == MAX_TOOL_ROUNDS:
                        hit_round_cap = True

                # Phase 2: Grounded structured brief synthesis
                yield _sse(
                    {
                        "type": "THOUGHT",
                        "content": "Synthesizing grounded research brief with citations...",
                    }
                )
                synth_prompt = (
                    "Synthesize your final answer into the required JSON schema strictly from "
                    "the tool outputs and conversation context above. Match the user's language "
                    "(Chinese if they asked in Chinese, English if they asked in English)."
                )
                if hit_round_cap:
                    synth_prompt += (
                        " Tool round cap reached: summarize verified facts gathered so far and "
                        "set requires_human_review=true."
                    )
                contents.append(
                    types.Content(role="user", parts=[types.Part.from_text(text=synth_prompt)])
                )

                final_resp = await genai_client.aio.models.generate_content(
                    model=MODEL_NAME,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION,
                        response_mime_type="application/json",
                        response_schema=ResearchBrief,
                        temperature=0.0,
                        thinking_config=types.ThinkingConfig(thinking_budget=0),
                    ),
                )
                if final_resp.usage_metadata:
                    total_in_tokens += final_resp.usage_metadata.prompt_token_count or 0
                    total_out_tokens += final_resp.usage_metadata.candidates_token_count or 0

                brief = ResearchBrief.model_validate_json(final_resp.text or "{}")
                if brief.confidence < 0.70 or hit_round_cap:
                    brief.requires_human_review = True

            total_ms = int((time.monotonic() - started) * 1000)
            est_cost = (total_in_tokens / 1_000_000) * INPUT_COST_PER_1M + (
                total_out_tokens / 1_000_000
            ) * OUTPUT_COST_PER_1M

            markdown = _format_brief_markdown(brief, used_tools, total_ms, est_cost)
            # Stream markdown smoothly in readable chunks
            chunk_size = 180
            for idx in range(0, len(markdown), chunk_size):
                yield _sse({"type": "FINAL_RESPONSE", "content": markdown[idx : idx + chunk_size]})
                await asyncio.sleep(0.01)

            for suggestion in _build_followups(
                mentioned_tickers, request.context_ticker, request.message
            ):
                yield _sse({"type": "SUGGESTION", "content": suggestion})

            yield "data: [DONE]\n\n"
        except Exception as exc:
            yield _sse(
                {
                    "type": "FINAL_RESPONSE",
                    "content": f"**API Error:** {exc}",
                }
            )
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# Serve built React SPA when frontend/dist is present (production Cloud Run / local build)
FRONTEND_DIST = SRC_DIR.parent / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
