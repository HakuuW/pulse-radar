"""Incremental news vectorization via GCP Vertex AI Gemini Embedding -> BigQuery.

Design choices:
- Auth: Enterprise Vertex AI via GCP ADC/IAM (zero static API keys; uses GCP billing/credits).
- Incremental: Queries only `stg_news` rows whose `news_id` is not yet in `raw.news_embeddings`.
- Dimensionality: 768-dim Matryoshka vectors (4x smaller/faster in BigQuery vs 3072-dim).
- Resilience: Batch checkpointing (100 rows/load job) + exponential backoff on 429/5xx errors
  (and fail-fast on permanent 400/401/402/403 auth/billing errors).
"""

from __future__ import annotations

import math
import os
import time
from datetime import UTC, datetime

import pandas as pd
from dotenv import load_dotenv
from google import genai
from google.cloud import bigquery
from google.cloud.exceptions import NotFound
from google.genai import types

load_dotenv()

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIM = 768
VERTEX_LOCATION = os.environ.get("GCP_VERTEX_LOCATION", "us-central1")
BATCH_SIZE = 100
MAX_RETRIES = 4
TARGET_DATASET = "raw"
TARGET_TABLE = "news_embeddings"

EMBEDDINGS_SCHEMA = [
    bigquery.SchemaField("news_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("embedding", "FLOAT64", mode="REPEATED"),
    bigquery.SchemaField("model", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("embedded_at", "TIMESTAMP", mode="REQUIRED"),
]


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _embed_batch_with_retry(
    client: genai.Client,
    texts: list[str],
    model: str = EMBEDDING_MODEL,
    dim: int = EMBEDDING_DIM,
) -> list[list[float]]:
    for attempt in range(MAX_RETRIES + 1):
        try:
            resp = client.models.embed_content(
                model=model,
                contents=texts,
                config=types.EmbedContentConfig(output_dimensionality=dim),
            )
            if not resp.embeddings:
                raise RuntimeError("Empty embeddings response from Vertex AI.")
            return [_l2_normalize(list(e.values)) for e in resp.embeddings if e.values]
        except Exception as exc:
            msg = str(exc)
            # Only retry transient rate-limit (429) or server errors (500/503);
            # fail fast on permanent auth/billing errors (400/401/402/403).
            retryable = any(code in msg for code in ("429 ", "500 ", "503 "))
            if not retryable or attempt == MAX_RETRIES:
                raise
            wait_sec = 2 ** (attempt + 1)
            print(f"[WARN] Retryable error ({msg[:80]}). Backing off {wait_sec}s...")
            time.sleep(wait_sec)
    raise RuntimeError("Unreachable retry state")


def _fetch_pending_news(bq_client: bigquery.Client, project_id: str) -> list[tuple[str, str]]:
    """Return (news_id, embed_text) rows from stg_news not yet present in raw.news_embeddings."""
    target_ref = f"{project_id}.{TARGET_DATASET}.{TARGET_TABLE}"
    stg_table = f"`{project_id}.radar_staging.stg_news`"

    try:
        bq_client.get_table(target_ref)
        query = f"""
            select s.news_id, s.embed_text
            from {stg_table} s
            left join `{target_ref}` e
                on s.news_id = e.news_id
            where e.news_id is null
            order by s.published_at desc
        """
    except NotFound:
        query = f"""
            select news_id, embed_text
            from {stg_table}
            order by published_at desc
        """

    rows = bq_client.query(query).result()
    return [(r.news_id, r.embed_text) for r in rows]


def embed_new_articles() -> None:
    project_id = os.environ.get("GCP_PROJECT_ID")
    if not project_id:
        raise RuntimeError("Missing GCP_PROJECT_ID environment variable (set it in .env).")

    bq_client = bigquery.Client(project=project_id)
    pending = _fetch_pending_news(bq_client, project_id)
    if not pending:
        print("All stg_news rows are already embedded. 0 API calls made.")
        return

    print(
        f"Found {len(pending):,} unembedded news rows. "
        f"Using Vertex AI ({VERTEX_LOCATION}) {EMBEDDING_MODEL} ({EMBEDDING_DIM}-dim)..."
    )
    genai_client = genai.Client(
        vertexai=True,
        project=project_id,
        location=VERTEX_LOCATION,
    )

    target_ref = f"{project_id}.{TARGET_DATASET}.{TARGET_TABLE}"
    job_config = bigquery.LoadJobConfig(
        schema=EMBEDDINGS_SCHEMA,
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
    )

    total_written = 0
    started = time.monotonic()

    for start in range(0, len(pending), BATCH_SIZE):
        batch = pending[start : start + BATCH_SIZE]
        ids = [item[0] for item in batch]
        texts = [item[1] for item in batch]

        vectors = _embed_batch_with_retry(genai_client, texts)
        now_utc = datetime.now(UTC).replace(tzinfo=None)

        df_batch = pd.DataFrame(
            {
                "news_id": ids,
                "embedding": vectors,
                "model": EMBEDDING_MODEL,
                "embedded_at": now_utc,
            }
        )
        load_job = bq_client.load_table_from_dataframe(df_batch, target_ref, job_config=job_config)
        load_job.result()

        total_written += len(batch)
        print(f"  Checkpoint written: {total_written:,} / {len(pending):,}")

    elapsed = time.monotonic() - started
    table = bq_client.get_table(target_ref)
    print(
        f"Done in {elapsed:.1f}s! Embedded {total_written:,} rows "
        f"({EMBEDDING_DIM}-dim {EMBEDDING_MODEL}). "
        f"Total rows in {target_ref}: {table.num_rows:,}"
    )


if __name__ == "__main__":
    embed_new_articles()
