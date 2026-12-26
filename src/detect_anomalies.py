"""Deterministic anomaly detection over BigQuery `radar_marts.fct_stock_daily_metrics`.

Screens non-benchmark tickers using configurable statistical rules (0 LLM tokens):
  1. |return_zscore_20d| >= zscore_threshold AND |daily_return| >= min_abs_daily_return
  2. volume_ratio_20d >= volume_ratio_threshold AND |daily_return| >= min_abs_daily_return
"""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from datetime import date

from dotenv import load_dotenv
from google.cloud import bigquery
from tabulate import tabulate

load_dotenv()


@dataclass(frozen=True)
class AnomalyConfig:
    zscore_threshold: float = 2.0
    volume_ratio_threshold: float = 2.0
    min_abs_daily_return: float = 0.03  # 3% floor to filter low-vol noise


@dataclass(frozen=True)
class StockAnomaly:
    trade_date: date
    ticker: str
    sector: str
    close_price: float
    daily_return: float
    return_5d: float | None
    excess_return_vs_spy: float | None
    return_zscore_20d: float | None
    volume_ratio_20d: float | None
    triggered_rules: list[str]


def detect_anomalies(
    lookback_days: int = 1,
    config: AnomalyConfig = AnomalyConfig(),
) -> tuple[date, list[StockAnomaly]]:
    project_id = os.environ.get("GCP_PROJECT_ID")
    if not project_id:
        raise RuntimeError("Missing GCP_PROJECT_ID environment variable (set it in .env).")

    client = bigquery.Client(project=project_id)
    table = f"`{project_id}.radar_marts.fct_stock_daily_metrics`"

    # Query the most recent N trading days (leverages trade_date partitioning)
    query = f"""
        with recent_dates as (
            select distinct trade_date
            from {table}
            where trade_date >= date_sub(current_date(), interval 30 day)
            order by trade_date desc
            limit @lookback_days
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
            f.volume_ratio_20d
        from {table} f
        inner join recent_dates d
            on f.trade_date = d.trade_date
        where f.sector != 'benchmark_etf'
          and f.daily_return is not null
        order by f.trade_date desc, abs(coalesce(f.return_zscore_20d, 0)) desc
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("lookback_days", "INT64", lookback_days),
        ]
    )
    rows = list(client.query(query, job_config=job_config).result())
    if not rows:
        raise RuntimeError("No rows returned from radar_marts.fct_stock_daily_metrics.")

    latest_date: date = rows[0].trade_date
    anomalies: list[StockAnomaly] = []

    for r in rows:
        rules: list[str] = []
        abs_ret = abs(r.daily_return)

        if (
            r.return_zscore_20d is not None
            and abs(r.return_zscore_20d) >= config.zscore_threshold
            and abs_ret >= config.min_abs_daily_return
        ):
            rules.append(f"zscore({r.return_zscore_20d:+.2f})")

        if (
            r.volume_ratio_20d is not None
            and r.volume_ratio_20d >= config.volume_ratio_threshold
            and abs_ret >= config.min_abs_daily_return
        ):
            rules.append(f"vol_spike({r.volume_ratio_20d:.2f}x)")

        if rules:
            anomalies.append(
                StockAnomaly(
                    trade_date=r.trade_date,
                    ticker=r.ticker,
                    sector=r.sector,
                    close_price=r.close_price,
                    daily_return=r.daily_return,
                    return_5d=r.return_5d,
                    excess_return_vs_spy=r.excess_return_vs_spy,
                    return_zscore_20d=r.return_zscore_20d,
                    volume_ratio_20d=r.volume_ratio_20d,
                    triggered_rules=rules,
                )
            )

    return latest_date, anomalies


def main() -> None:
    parser = argparse.ArgumentParser(description="Screen BigQuery stock marts for daily anomalies.")
    parser.add_argument(
        "--days",
        type=int,
        default=1,
        help="Number of most recent trading days to scan (default: 1).",
    )
    args = parser.parse_args()

    latest_date, anomalies = detect_anomalies(lookback_days=args.days)
    print(
        f"Scanned last {args.days} trading day(s) (latest: {latest_date}). "
        f"Found {len(anomalies)} anomaly alert(s):\n"
    )
    if not anomalies:
        print("No anomalies triggered under current thresholds.")
        return

    table_rows = [
        (
            a.trade_date.isoformat(),
            a.ticker,
            a.sector,
            f"${a.close_price:.2f}",
            f"{a.daily_return * 100:+.2f}%",
            f"{a.return_5d * 100:+.2f}%" if a.return_5d is not None else "N/A",
            (
                f"{a.excess_return_vs_spy * 100:+.2f}%"
                if a.excess_return_vs_spy is not None
                else "N/A"
            ),
            f"{a.return_zscore_20d:+.2f}" if a.return_zscore_20d is not None else "N/A",
            f"{a.volume_ratio_20d:.2f}x" if a.volume_ratio_20d is not None else "N/A",
            ", ".join(a.triggered_rules),
        )
        for a in anomalies
    ]
    print(
        tabulate(
            table_rows,
            headers=[
                "date",
                "ticker",
                "sector",
                "close",
                "1d%",
                "5d%",
                "vs_SPY",
                "zscore",
                "vol_x",
                "rules",
            ],
            tablefmt="github",
        )
    )


if __name__ == "__main__":
    main()
