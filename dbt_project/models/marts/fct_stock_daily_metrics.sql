-- Mart / Fact table: Daily US stock metrics with BigQuery partitioning & clustering.
-- Grain: 1 row per (ticker, trade_date)
-- Computes:
--   1. daily_return & return_5d (5 trading days ~= 7 calendar days)
--   2. excess_return_vs_spy (alpha vs S&P 500 benchmark)
--   3. return_zscore_20d (rolling 20-day z-score excluding today to avoid look-ahead bias)
--   4. volume_ratio_20d (today's volume vs trailing 20-day average)

{{
    config(
        materialized='table',
        partition_by={
            "field": "trade_date",
            "data_type": "date",
            "granularity": "day",
        },
        cluster_by=["sector", "ticker"],
    )
}}

with prices as (
    select * from {{ ref('stg_stock_prices') }}
),

with_returns as (
    select
        price_id,
        ticker,
        trade_date,
        sector,
        open_price,
        high_price,
        low_price,
        close_price,
        volume,
        safe_divide(
            close_price - lag(close_price, 1) over (partition by ticker order by trade_date),
            lag(close_price, 1) over (partition by ticker order by trade_date)
        ) as daily_return,
        safe_divide(
            close_price - lag(close_price, 5) over (partition by ticker order by trade_date),
            lag(close_price, 5) over (partition by ticker order by trade_date)
        ) as return_5d,
        avg(volume) over (
            partition by ticker
            order by trade_date
            rows between 20 preceding and 1 preceding
        ) as avg_volume_20d
    from prices
),

spy_benchmark as (
    select
        trade_date,
        daily_return as spy_daily_return
    from with_returns
    where ticker = 'SPY'
),

with_excess as (
    select
        r.*,
        s.spy_daily_return,
        r.daily_return - s.spy_daily_return as excess_return_vs_spy
    from with_returns r
    left join spy_benchmark s
        on r.trade_date = s.trade_date
),

with_zscore as (
    select
        *,
        avg(excess_return_vs_spy) over (
            partition by ticker
            order by trade_date
            rows between 20 preceding and 1 preceding
        ) as excess_mean_20d,
        stddev_samp(excess_return_vs_spy) over (
            partition by ticker
            order by trade_date
            rows between 20 preceding and 1 preceding
        ) as excess_vol_20d
    from with_excess
)

select
    price_id,
    ticker,
    trade_date,
    sector,
    round(open_price, 4) as open_price,
    round(high_price, 4) as high_price,
    round(low_price, 4) as low_price,
    round(close_price, 4) as close_price,
    volume,
    round(daily_return, 6) as daily_return,
    round(return_5d, 6) as return_5d,
    round(spy_daily_return, 6) as spy_daily_return,
    round(excess_return_vs_spy, 6) as excess_return_vs_spy,
    round(
        safe_divide(excess_return_vs_spy - excess_mean_20d, excess_vol_20d),
        4
    ) as return_zscore_20d,
    round(safe_divide(volume, avg_volume_20d), 4) as volume_ratio_20d
from with_zscore
