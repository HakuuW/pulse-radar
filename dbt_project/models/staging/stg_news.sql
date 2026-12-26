-- Staging model for financial news:
-- 1. Strip Google News trailing " - Publisher" suffixes from titles.
-- 2. Normalize title text to catch cross-source exact title duplicates.
-- 3. Deduplicate by (ticker, normalized_title), preferring rows with rich summary text.
-- 4. Generate deterministic `news_id` (content hash) and contextual `embed_text`.

with source as (
    select * from {{ source('raw_market', 'raw_news') }}
),

cleaned as (
    select
        upper(trim(ticker)) as ticker,
        source_channel,
        trim(publisher) as publisher,
        -- Strip trailing " - Publisher Name" commonly appended by Google News RSS
        trim(
            case
                when source_channel = 'google_news_rss'
                    then regexp_replace(title, r'\s+-\s+[^-]+$', '')
                else title
            end
        ) as clean_title,
        trim(coalesce(summary, '')) as summary,
        trim(url) as url,
        published_at,
        date(published_at) as published_date,
        fetched_at
    from source
    where ticker is not null
      and title is not null
      and trim(title) != ''
      and published_at is not null
),

normalized as (
    select
        *,
        trim(
            regexp_replace(
                lower(clean_title),
                r'[^a-z0-9]+',
                ' '
            )
        ) as normalized_title
    from cleaned
),

deduped as (
    select
        to_hex(sha256(concat(ticker, '|', normalized_title))) as news_id,
        ticker,
        source_channel,
        publisher,
        clean_title,
        normalized_title,
        summary,
        url,
        published_at,
        published_date,
        fetched_at,
        -- Contextual text ready for embeddings & hybrid search
        case
            when length(summary) > 0
                then concat('[', ticker, '] ', clean_title, '. ', summary)
            else concat('[', ticker, '] ', clean_title)
        end as embed_text
    from normalized
    where normalized_title != ''
    qualify row_number() over (
        partition by ticker, normalized_title
        order by
            length(summary) desc,
            published_at asc,
            fetched_at desc
    ) = 1
)

select * from deduped
