# Build from the repository root. No model weights, credentials, or household data are copied.
FROM ghcr.io/astral-sh/uv:0.13.0 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RELAY_MEDIA_ROOT=/var/lib/curious-relay/media \
    LANGSMITH_TRACING=false \
    LANGCHAIN_TRACING_V2=false \
    PATH=/app/.venv/bin:$PATH
WORKDIR /app
RUN apt-get update \
    && apt-get install --yes --no-install-recommends libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock alembic.ini ./
COPY packages/domain ./packages/domain
COPY services ./services
COPY infra/alembic ./infra/alembic
COPY content/demo ./content/demo
COPY scripts ./scripts
COPY evals ./evals
RUN uv sync --frozen --no-dev --extra speech \
    && useradd --uid 10001 --create-home relay \
    && mkdir -p /var/lib/curious-relay/media \
    && chown -R relay:relay /var/lib/curious-relay
USER relay
EXPOSE 8000
CMD ["uvicorn", "services.api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
