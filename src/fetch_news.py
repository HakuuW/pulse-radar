"""Fetch recent financial news for our 50 US tickers from Yahoo Finance & Google News RSS.

Returns a raw DataFrame (intentionally preserving cross-source duplicates and publisher
suffixes so downstream dbt staging + semantic deduplication can clean them cleanly).
"""

from __future__ import annotations

import argparse
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import pandas as pd
import yfinance as yf
from tabulate import tabulate

from fetch_prices import SECTOR_TICKERS

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"


def _fetch_yfinance_news(ticker: str, fetched_at: datetime) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    try:
        items = yf.Ticker(ticker).news or []
    except Exception as exc:
        print(f"[WARN] yfinance news failed for {ticker}: {exc}")
        return rows

    for item in items:
        content = item.get("content") or {}
        title = (content.get("title") or "").strip()
        if not title:
            continue

        canonical = content.get("canonicalUrl") or {}
        click_through = content.get("clickThroughUrl") or {}
        url = (canonical.get("url") or click_through.get("url") or "").strip()
        provider = (content.get("provider") or {}).get("displayName") or "Yahoo Finance"
        summary = (content.get("summary") or "").strip()

        pub_raw = content.get("pubDate") or content.get("displayTime")
        published_at: datetime | None = None
        if pub_raw:
            try:
                published_at = datetime.fromisoformat(
                    str(pub_raw).replace("Z", "+00:00")
                ).astimezone(UTC).replace(tzinfo=None)
            except ValueError:
                published_at = None

        rows.append(
            {
                "ticker": ticker,
                "source_channel": "yfinance",
                "publisher": str(provider).strip(),
                "title": title,
                "summary": summary,
                "url": url,
                "published_at": published_at,
                "fetched_at": fetched_at,
            }
        )
    return rows


def _fetch_google_news_rss(
    ticker: str, fetched_at: datetime, max_items: int = 8
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    query = urllib.parse.quote(f"{ticker} stock when:7d")
    rss_url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"

    try:
        req = urllib.request.Request(rss_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as resp:
            root = ET.fromstring(resp.read())
    except Exception as exc:
        print(f"[WARN] Google News RSS failed for {ticker}: {exc}")
        return rows

    for item in root.findall(".//item")[:max_items]:
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        url = (item.findtext("link") or "").strip()
        publisher = (item.findtext("source") or "Google News").strip()
        pub_raw = item.findtext("pubDate")
        published_at: datetime | None = None
        if pub_raw:
            try:
                published_at = parsedate_to_datetime(pub_raw).astimezone(UTC).replace(tzinfo=None)
            except (TypeError, ValueError):
                published_at = None

        rows.append(
            {
                "ticker": ticker,
                "source_channel": "google_news_rss",
                "publisher": publisher,
                "title": title,
                "summary": "",
                "url": url,
                "published_at": published_at,
                "fetched_at": fetched_at,
            }
        )
    return rows


def fetch_news_for_tickers(
    tickers: list[str] | None = None,
    google_max_per_ticker: int = 8,
    max_workers: int = 8,
) -> pd.DataFrame:
    if tickers is None:
        tickers = [t for group in SECTOR_TICKERS.values() for t in group]

    fetched_at = datetime.now(UTC).replace(tzinfo=None)
    all_rows: list[dict[str, object]] = []

    def _fetch_one(t: str) -> list[dict[str, object]]:
        return _fetch_yfinance_news(t, fetched_at) + _fetch_google_news_rss(
            t, fetched_at, max_items=google_max_per_ticker
        )

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_fetch_one, t): t for t in tickers}
        for fut in as_completed(futures):
            all_rows.extend(fut.result())

    if not all_rows:
        return pd.DataFrame(
            columns=[
                "ticker",
                "source_channel",
                "publisher",
                "title",
                "summary",
                "url",
                "published_at",
                "fetched_at",
            ]
        )

    df = pd.DataFrame(all_rows)
    return df.sort_values(["published_at", "ticker"], ascending=[False, True]).reset_index(
        drop=True
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch recent US stock news.")
    parser.add_argument(
        "--tickers",
        type=str,
        default="",
        help="Optional comma-separated tickers (default: all 50 tickers).",
    )
    args = parser.parse_args()

    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()] or None
    df = fetch_news_for_tickers(tickers=tickers)

    print(f"Total raw news rows: {len(df):,}")
    print(f"Unique tickers covered: {df['ticker'].nunique()}")
    print("Breakdown by channel:")
    print(df["source_channel"].value_counts().to_string())
    print(f"\nUnique URLs: {df['url'].nunique():,} / {len(df):,}")

    # Show sample rows for NVDA or first ticker
    sample_ticker = "NVDA" if "NVDA" in df["ticker"].values else df["ticker"].iloc[0]
    sample = df[df["ticker"] == sample_ticker].head(8)[
        ["published_at", "source_channel", "publisher", "title"]
    ].copy()
    sample["title"] = sample["title"].str.slice(0, 72)
    print(f"\n=== Sample news for {sample_ticker} ===")
    print(tabulate(sample, headers="keys", tablefmt="github", showindex=False))


if __name__ == "__main__":
    main()
