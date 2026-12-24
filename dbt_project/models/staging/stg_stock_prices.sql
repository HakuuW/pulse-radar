-- Staging model for daily US stock prices:
-- 1. Filter out null keys and invalid prices/volumes.
-- 2. Cast trade_date to BigQuery DATE and normalize ticker casing.
-- 3. Deduplicate repeated loads by (ticker, trade_date), keeping latest fetched_at.

with source as (
    select * from {{ source('raw_market', 'raw_stock_prices') }}
),

cleaned as (
    select
        upper(trim(ticker)) as ticker,
        cast(trade_date as date) as trade_date,
        sector,
        cast(open as float64) as open_price,
        cast(high as float64) as high_price,
        cast(low as float64) as low_price,
        cast(close as float64) as close_price,
        cast(volume as int64) as volume,
        fetched_at
    from source
    where ticker is not null
      and trade_date is not null
      and close is not null
      and close > 0
      and (volume is null or volume >= 0)
)

select
    concat(ticker, '_', cast(trade_date as string)) as price_id,
    ticker,
    trade_date,
    sector,
    open_price,
    high_price,
    low_price,
    close_price,
    coalesce(volume, 0) as volume,
    fetched_at
from cleaned
qualify row_number() over (
    partition by ticker, trade_date
    order by fetched_at desc
) = 1
