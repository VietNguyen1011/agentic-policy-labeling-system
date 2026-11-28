# Backend image: API, Celery workers and scripts all run from this image.
# Build context is the repo root (config/, policies/ and data/ live there).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PATH=/opt/venv/bin:$PATH \
    REPO_ROOT=/app \
    UV_HTTP_TIMEOUT=180 \
    UV_CONCURRENT_DOWNLOADS=4

RUN pip install --no-cache-dir uv==0.10.10

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-install-project

COPY backend/ /app/backend/
COPY config/ /app/config/
COPY policies/ /app/policies/
COPY data/eval_ids.txt data/dev_sample_ids.txt* data/demo_v2_ids.txt* data/seed_labels.jsonl* /app/data/
RUN chmod +x /app/backend/scripts/start_api.sh

EXPOSE 8000
CMD ["/app/backend/scripts/start_api.sh"]
