.PHONY: load load-news embed dbt-run dbt-test anomalies pipeline mcp eval lint web frontend-build

# Auto-load local .env if present
ifneq (,$(wildcard ./.env))
    include .env
    export
endif

load:
	uv run python src/load_to_bigquery.py

load-news:
	uv run python src/load_news_to_bigquery.py

embed:
	uv run python src/embed_news.py

dbt-run:
	uv run dbt run --project-dir dbt_project --profiles-dir dbt_project

dbt-test:
	uv run dbt test --project-dir dbt_project --profiles-dir dbt_project

anomalies:
	uv run python src/detect_anomalies.py --days 5

pipeline:
	uv run python src/run_daily_pipeline.py --price-period 5d

mcp:
	uv run python src/mcp_server.py --transport stdio

eval:
	uv run python src/eval_agent.py

lint:
	uv run ruff check src

frontend-build:
	cd frontend && npm ci && npm run build

web:
	uv run uvicorn api:app --app-dir src --host 127.0.0.1 --port 8080 --reload
