# syntax=docker/dockerfile:1
# SitWell cloud sync server. Build context must be the repository root because the
# server depends on the workspace package packages/protocol:
#   docker build -f apps/server/Dockerfile -t sitwell-server .
# (deploy/compose.yaml does this for you.)

ARG PYTHON_IMAGE=python:3.12-slim-bookworm

# ---------------------------------------------------------------- build stage
FROM ${PYTHON_IMAGE} AS build
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=python3.12 \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src

# 1) third-party dependencies only (cached until uv.lock / pyproject files change).
#    Every workspace member's pyproject must exist for uv to read the workspace.
COPY pyproject.toml uv.lock ./
COPY apps/server/pyproject.toml apps/server/pyproject.toml
COPY apps/desktop/pyproject.toml apps/desktop/pyproject.toml
COPY packages/protocol/pyproject.toml packages/protocol/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package sitwell-server --no-install-workspace

# 2) our packages, installed as regular (non-editable) wheels.
COPY packages/protocol packages/protocol
COPY apps/server apps/server
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package sitwell-server --no-editable

# ---------------------------------------------------------------- runtime stage
FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --system --gid 10001 sitwell \
    && useradd --system --uid 10001 --gid sitwell --no-create-home --home-dir /app sitwell
COPY --from=build --chown=root:root /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
USER sitwell
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"]
# Apply migrations, then serve. Add --proxy-headers --forwarded-allow-ips=<proxy ip> behind a reverse proxy.
CMD ["sh", "-c", "sitwell-server migrate && exec sitwell-server serve --host 0.0.0.0 --port 8000"]
