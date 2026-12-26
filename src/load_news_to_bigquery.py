"""Load raw financial news into BigQuery (`raw.raw_news`)."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from google.cloud import bigquery

from fetch_news import fetch_news_for_tickers

load_dotenv()

DATASET_ID = "raw"
TABLE_ID = "raw_news"
LOCATION = "US"

RAW_NEWS_SCHEMA = [
    bigquery.SchemaField("ticker", "STRING"),
    bigquery.SchemaField("source_channel", "STRING"),
    bigquery.SchemaField("publisher", "STRING"),
    bigquery.SchemaField("title", "STRING"),
    bigquery.SchemaField("summary", "STRING"),
    bigquery.SchemaField("url", "STRING"),
    bigquery.SchemaField("published_at", "TIMESTAMP"),
    bigquery.SchemaField("fetched_at", "TIMESTAMP"),
]


def load_raw_news() -> None:
    project_id = os.environ.get("GCP_PROJECT_ID")
    if not project_id:
        raise RuntimeError("Missing GCP_PROJECT_ID environment variable (set it in .env).")

    df = fetch_news_for_tickers()
    if df.empty:
        print("No news fetched; skipping BigQuery load.")
        return
    print(f"Fetched {len(df):,} raw news rows across {df['ticker'].nunique()} tickers.")

    client = bigquery.Client(project=project_id)

    dataset_ref = bigquery.Dataset(f"{project_id}.{DATASET_ID}")
    dataset_ref.location = LOCATION
    client.create_dataset(dataset_ref, exists_ok=True)

    table_ref = f"{project_id}.{DATASET_ID}.{TABLE_ID}"
    job_config = bigquery.LoadJobConfig(
        schema=RAW_NEWS_SCHEMA,
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
    )

    job = client.load_table_from_dataframe(df, table_ref, job_config=job_config)
    job.result()

    table = client.get_table(table_ref)
    print(f"Loaded into {table_ref}. Total rows now in BigQuery: {table.num_rows:,}")


if __name__ == "__main__":
    load_raw_news()
