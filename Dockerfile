# Stage / Base: slim official Python 3.12 Linux image + uv binary
FROM python:3.12-slim

# Copy static uv binary from official Astral image (fast, reproducible installs)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Layer 1 & 2 (Cached!): Copy ONLY dependency manifests first and install packages.
# Changing code in src/ or dbt_project/ will NOT invalidate this heavy install layer!
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Layer 3 (Fast!): Copy application code and dbt project last.
COPY src/ ./src/
COPY dbt_project/ ./dbt_project/

# Put the virtualenv's python & dbt directly on PATH
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1

# Default command executed by Cloud Run Jobs
ENTRYPOINT ["python", "src/run_daily_pipeline.py"]
CMD ["--price-period", "5d"]
