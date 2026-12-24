"""Load raw daily stock prices into BigQuery (`raw.raw_stock_prices`)."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from google.cloud import bigquery

from fetch_prices import fetch_daily_prices

load_dotenv()

DATASET_ID = "raw"
TABLE_ID = "raw_stock_prices"
LOCATION = "US"


def load_raw_prices(period: str = "2y") -> None:
    project_id = os.environ.get("GCP_PROJECT_ID")
    if not project_id:
        raise RuntimeError("Missing GCP_PROJECT_ID environment variable (set it in .env).")

    df = fetch_daily_prices(period=period)
    print(f"Fetched {len(df):,} rows across {df['ticker'].nunique()} tickers.")

    client = bigquery.Client(project=project_id)

    # 1. Ensure the `raw` dataset exists
    dataset_ref = bigquery.Dataset(f"{project_id}.{DATASET_ID}")
    dataset_ref.location = LOCATION
    client.create_dataset(dataset_ref, exists_ok=True)

    # 2. Append raw rows into `raw.raw_stock_prices` (append-only raw landing table)
    table_ref = f"{project_id}.{DATASET_ID}.{TABLE_ID}"
    job_config = bigquery.LoadJobConfig(
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
        autodetect=True,
    )

    job = client.load_table_from_dataframe(df, table_ref, job_config=job_config)
    job.result()

    table = client.get_table(table_ref)
    print(f"Loaded into {table_ref}. Total rows now in BigQuery: {table.num_rows:,}")


if __name__ == "__main__":
    load_raw_prices(period="2y")
