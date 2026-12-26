-- Mart table: Semantically deduplicated financial news with 768-dim vectors.
-- Design decisions:
--   1. High-precision cosine similarity threshold (>= 0.90 within 48h per ticker)
--      so distinct news angles are never accidentally dropped; minor overlap is
--      easily handled by the downstream LLM.
--   2. Preserves all rows with `is_canonical` flag + `related_article_count`
--      so RAG retrieves only canonical rows while surfacing multi-source buzz.
--   3. Partitioned by `published_date` and clustered by `ticker, is_canonical`.

{{
    config(
        materialized='table',
        partition_by={
            "field": "published_date",
            "data_type": "date",
            "granularity": "day",
        },
        cluster_by=["ticker", "is_canonical"],
    )
}}

with news as (
    select * from {{ ref('stg_news') }}
),

embeddings as (
    select
        news_id,
        embedding,
        model as embedding_model,
        embedded_at
    from {{ source('raw_market', 'news_embeddings') }}
    qualify row_number() over (
        partition by news_id
        order by embedded_at desc
    ) = 1
),

base as (
    select
        n.news_id,
        n.ticker,
        n.source_channel,
        n.publisher,
        n.clean_title,
        n.summary,
        n.url,
        n.published_at,
        n.published_date,
        n.embed_text,
        e.embedding,
        e.embedding_model,
        -- Higher priority (smaller rank) = has rich summary first, then earliest published
        row_number() over (
            partition by n.ticker
            order by
                case when length(n.summary) > 0 then 0 else 1 end asc,
                length(n.summary) desc,
                n.published_at asc,
                n.news_id asc
        ) as priority_rank
    from news n
    inner join embeddings e
        on n.news_id = e.news_id
),

-- For each article `b`, find the highest-priority article `a` within 48h with cosine_sim >= 0.90
duplicate_matches as (
    select
        b.news_id as dup_news_id,
        a.news_id as matched_canonical_id,
        round(1.0 - ml.distance(a.embedding, b.embedding, 'COSINE'), 4) as matched_cosine_sim
    from base a
    inner join base b
        on a.ticker = b.ticker
        and a.priority_rank < b.priority_rank
        and abs(timestamp_diff(a.published_at, b.published_at, hour)) <= 48
    where 1.0 - ml.distance(a.embedding, b.embedding, 'COSINE') >= 0.90
    qualify row_number() over (
        partition by b.news_id
        order by a.priority_rank asc
    ) = 1
),

resolved as (
    select
        b.news_id,
        b.ticker,
        b.source_channel,
        b.publisher,
        b.clean_title,
        b.summary,
        b.url,
        b.published_at,
        b.published_date,
        b.embed_text,
        b.embedding,
        b.embedding_model,
        coalesce(d.matched_canonical_id, b.news_id) as canonical_news_id,
        (d.dup_news_id is null) as is_canonical,
        d.matched_cosine_sim
    from base b
    left join duplicate_matches d
        on b.news_id = d.dup_news_id
),

cluster_counts as (
    select
        canonical_news_id,
        count(*) as related_article_count
    from resolved
    group by 1
)

select
    r.news_id,
    r.ticker,
    r.source_channel,
    r.publisher,
    r.clean_title,
    r.summary,
    r.url,
    r.published_at,
    r.published_date,
    r.embed_text,
    r.embedding,
    r.embedding_model,
    r.canonical_news_id,
    r.is_canonical,
    r.matched_cosine_sim,
    c.related_article_count
from resolved r
inner join cluster_counts c
    on r.canonical_news_id = c.canonical_news_id
