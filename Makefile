.PHONY: load dbt-run dbt-test lint

# Auto-load local .env if present
ifneq (,$(wildcard ./.env))
    include .env
    export
endif

load:
	uv run python src/load_to_bigquery.py

dbt-run:
	uv run dbt run --project-dir dbt_project --profiles-dir dbt_project

dbt-test:
	uv run dbt test --project-dir dbt_project --profiles-dir dbt_project

lint:
	uv run ruff check src
