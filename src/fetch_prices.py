"""Fetch 2 years of daily OHLCV prices for 50 US AI/Tech/Gaming stocks."""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd
import yfinance as yf
from tabulate import tabulate

SECTOR_TICKERS: dict[str, list[str]] = {
    "ai_semis": [
        "NVDA", "AMD", "AVGO", "TSM", "ASML", "MU", "QCOM", "INTC", "ARM", "MRVL", "SMCI",
    ],
    "cloud_mega": ["MSFT", "GOOGL", "AMZN", "META", "AAPL", "ORCL", "IBM", "TSLA"],
    "ai_data_saas": [
        "PLTR", "SNOW", "DDOG", "MDB", "CRWD", "PANW",
        "NET", "NOW", "CRM", "ADBE", "APP", "AI", "PATH",
    ],
    "gaming_media": ["NFLX", "RBLX", "TTWO", "EA", "U", "SONY", "NTDOY", "DIS"],
    "consumer_fintech": ["UBER", "ABNB", "SHOP", "SPOT", "COIN", "HOOD", "PYPL", "XYZ"],
    "benchmark_etf": ["SPY", "QQQ"],
}


def fetch_daily_prices(period: str = "2y") -> pd.DataFrame:
    ticker_to_sector = {
        ticker: sector
        for sector, tickers in SECTOR_TICKERS.items()
        for ticker in tickers
    }
    tickers = list(ticker_to_sector.keys())

    raw = yf.download(
        tickers=tickers,
        period=period,
        interval="1d",
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )

    fetched_at = datetime.now(UTC).replace(tzinfo=None)
    frames: list[pd.DataFrame] = []

    for ticker in tickers:
        if ticker not in raw.columns.get_level_values(0):
            print(f"[WARN] Missing ticker in download: {ticker}")
            continue
        df = raw[ticker].dropna(how="all").reset_index()
        if df.empty:
            print(f"[WARN] Empty data for ticker: {ticker}")
            continue
        df = df.rename(
            columns={
                "Date": "trade_date",
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Volume": "volume",
            }
        )
        df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
        df["ticker"] = ticker
        df["sector"] = ticker_to_sector[ticker]
        df["fetched_at"] = fetched_at
        frames.append(
            df[
                [
                    "trade_date",
                    "ticker",
                    "sector",
                    "open",
                    "high",
                    "low",
                    "close",
                    "volume",
                    "fetched_at",
                ]
            ]
        )

    result = pd.concat(frames, ignore_index=True)
    return result.sort_values(["trade_date", "ticker"]).reset_index(drop=True)


if __name__ == "__main__":
    df = fetch_daily_prices(period="2y")
    print(f"Total rows: {len(df):,}")
    print(f"Unique tickers: {df['ticker'].nunique()} / 50")
    print(f"Date range: {df['trade_date'].min()} -> {df['trade_date'].max()}")
    print("\n=== Latest 10 rows ===")
    print(tabulate(df.tail(10), headers="keys", tablefmt="github", showindex=False))
