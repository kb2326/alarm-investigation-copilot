# One Python image for the simulator, the MCP server, retrieval and the backend.
# Each compose service picks its own command (see docker-compose.yml).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.24 /uv /uvx /usr/local/bin/

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
# Layer 1: third-party dependencies only, keyed on the manifests, so code edits reuse the cache.
# (Every workspace member's pyproject.toml is listed because uv reads them to resolve.)
COPY pyproject.toml uv.lock ./
COPY apps/alarm-api-simulator/pyproject.toml apps/alarm-api-simulator/
COPY apps/backend/pyproject.toml apps/backend/
COPY connectors/obs/pyproject.toml connectors/obs/
COPY connectors/contracts/pyproject.toml connectors/contracts/
COPY connectors/toolsources/pyproject.toml connectors/toolsources/
COPY mcp-servers/alarm-management/pyproject.toml mcp-servers/alarm-management/
COPY rag/pyproject.toml rag/
RUN uv sync --frozen --no-dev --all-packages --no-install-workspace

# Layer 2: the code, then the workspace members themselves (editable, so they resolve in /app).
COPY . .
RUN uv sync --frozen --no-dev --all-packages

# Non-root user. /data holds the RAG index and the embedding-model cache (named volumes).
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /data/rag-index /data/models \
    && chown -R app:app /data
USER app
