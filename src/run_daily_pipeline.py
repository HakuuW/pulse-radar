"""Daily pipeline orchestrator (Cloud Run Jobs entrypoint).

Design decisions:
- Incremental overlap: defaults to `--price-period 5d` (idempotent via dbt staging
  deduplication) while supporting `--price-period 2y` for full backfills.
- Branch isolation (Strategy B): Prices branch and News branch run independently so
  a transient news/RSS outage never blocks daily stock anomaly detection.
- Strict quality gates: within each branch, `dbt test` failure immediately blocks
  downstream consumers (no anomaly alerts or Vertex AI embeddings on bad data).
- Exit code: returns 1 if either branch fails so Cloud Run / Monitoring alerts trigger.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from tabulate import tabulate

from detect_anomalies import detect_anomalies
from embed_news import embed_new_articles
from load_news_to_bigquery import load_raw_news
from load_to_bigquery import load_raw_prices

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = PROJECT_ROOT / "dbt_project"


@dataclass
class StepResult:
    branch: str
    step: str
    status: str
    duration_sec: float
    detail: str = ""


def _run_dbt(command: str, select: list[str]) -> None:
    dbt_bin = Path(sys.executable).parent / "dbt"
    cmd = [
        str(dbt_bin),
        command,
        "--project-dir",
        str(DBT_DIR),
        "--profiles-dir",
        str(DBT_DIR),
        "--select",
        *select,
    ]
    proc = subprocess.run(cmd, env=os.environ.copy(), capture_output=True, text=True)
    if proc.returncode != 0:
        tail = "\n".join((proc.stdout + "\n" + proc.stderr).strip().splitlines()[-15:])
        raise RuntimeError(f"dbt {command} failed:\n{tail}")


def _run_branch(
    branch_name: str,
    steps: list[tuple[str, object]],
    results: list[StepResult],
) -> bool:
    """Execute steps sequentially within one branch; halt this branch on first failure."""
    print(f"\n========== Branch: {branch_name} ==========")
    for step_name, fn in steps:
        t0 = time.monotonic()
        print(f"-> [{branch_name}] Running: {step_name} ...")
        try:
            detail = fn()  # type: ignore[operator]
            elapsed = time.monotonic() - t0
            results.append(
                StepResult(branch_name, step_name, "PASS", elapsed, str(detail or ""))
            )
            print(f"   PASS ({elapsed:.1f}s) {detail or ''}")
        except Exception as exc:
            elapsed = time.monotonic() - t0
            msg = str(exc).splitlines()[0][:120]
            results.append(StepResult(branch_name, step_name, "FAIL", elapsed, msg))
            print(f"   FAIL ({elapsed:.1f}s): {exc}")
            print(f"   [GATE] Halting remaining steps in branch '{branch_name}'.")
            return False
    return True


def run_daily_pipeline(price_period: str = "5d", anomaly_days: int = 1) -> int:
    results: list[StepResult] = []
    started = time.monotonic()

    def _detect_step() -> str:
        latest_date, alerts = detect_anomalies(lookback_days=anomaly_days)
        tickers = ", ".join(a.ticker for a in alerts) if alerts else "none"
        return f"latest={latest_date}, alerts={len(alerts)} ({tickers})"

    prices_ok = _run_branch(
        "prices",
        [
            ("load_raw_prices", lambda: load_raw_prices(period=price_period)),
            (
                "dbt_run_prices",
                lambda: _run_dbt("run", ["stg_stock_prices", "fct_stock_daily_metrics"]),
            ),
            (
                "dbt_test_prices",
                lambda: _run_dbt("test", ["stg_stock_prices", "fct_stock_daily_metrics"]),
            ),
            ("detect_anomalies", _detect_step),
        ],
        results,
    )

    news_ok = _run_branch(
        "news",
        [
            ("load_raw_news", load_raw_news),
            ("dbt_run_stg_news", lambda: _run_dbt("run", ["stg_news"])),
            ("dbt_test_stg_news", lambda: _run_dbt("test", ["stg_news"])),
            ("embed_new_articles", embed_new_articles),
            ("dbt_run_mart_news", lambda: _run_dbt("run", ["mart_news_deduped"])),
            ("dbt_test_mart_news", lambda: _run_dbt("test", ["mart_news_deduped"])),
        ],
        results,
    )

    total_sec = time.monotonic() - started
    print(f"\n========== Pipeline Summary ({total_sec:.1f}s) ==========")
    rows = [
        (r.branch, r.step, r.status, f"{r.duration_sec:.1f}s", r.detail)
        for r in results
    ]
    print(
        tabulate(
            rows,
            headers=["branch", "step", "status", "duration", "detail"],
            tablefmt="github",
        )
    )

    if not (prices_ok and news_ok):
        print("\n[ERROR] One or more branches failed.")
        return 1
    print("\n[OK] All branches and dbt quality gates passed.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run daily Pulse Radar ETL pipeline.")
    parser.add_argument(
        "--price-period",
        type=str,
        default="5d",
        help="yfinance period window (default: 5d incremental; use 2y for backfill).",
    )
    parser.add_argument(
        "--anomaly-days",
        type=int,
        default=1,
        help="Number of recent trading days to screen for anomalies (default: 1).",
    )
    args = parser.parse_args()
    sys.exit(run_daily_pipeline(price_period=args.price_period, anomaly_days=args.anomaly_days))


if __name__ == "__main__":
    main()
