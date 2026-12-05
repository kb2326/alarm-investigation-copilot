# One Python image for the simulator, the MCP server, retrieval and the backend.
# Each compose service picks its own command (see docker-compose.yml).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
COPY . .
# --all-packages installs every workspace member (the root project itself has no runtime deps).
RUN uv sync --frozen --no-dev --all-packages

# Non-root user. /data holds the RAG index and the embedding-model cache (named volumes).
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /data/rag-index /data/models \
    && chown -R app:app /data
USER app
