# ADORA FastAPI Backend — Render Free Web Service (512 MB RAM, 0.1 CPU, Singapore)
# Build context: repository root (.)
# Dockerfile path: services/api/Dockerfile
# Security invariants:
#   - Non-root user `adora`
#   - Locked Python dependencies from `services/api/requirements.lock`
#   - Zero secrets, zero `.env` files, zero unauthorized external datasets baked in
#   - Zero automatic database migrations at container startup

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

COPY services/api/requirements.lock /build/requirements.lock
# Exclude dev/offline-acquisition-only packages from the lean Render Free runtime image
# while preserving exact locked versions from requirements.lock.
RUN grep -viE '^(duckdb|osmium|mypy|mypy_extensions|pytest|pytest-asyncio|pypdf|ruff|iniconfig|pluggy|pygments|colorama|librt|pathspec|numpy|shapely)==' /build/requirements.lock > /build/requirements.runtime.lock \
    && python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install --requirement /build/requirements.runtime.lock


FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PORT=10000 \
    ADORA_ENVIRONMENT=production \
    ADORA_CLOUD_RUNTIME_ENABLED=true \
    ADORA_DISABLE_API_DOCS=true

# Minimal OS runtime libraries for Vietnamese PDF fonts and WebP support.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        fonts-dejavu-core \
        libwebp7 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 adora \
    && useradd --uid 10001 --gid adora --create-home --shell /usr/sbin/nologin adora

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv

# Copy strictly required backend source, Alembic migrations, and committed compact fixtures.
# Never copy external data workspaces, local secrets, evidence packages, or frontend code.
COPY services/api/app /app/services/api/app
COPY services/api/alembic /app/services/api/alembic
COPY services/api/alembic.ini /app/services/api/alembic.ini
COPY services/api/scripts /app/services/api/scripts
COPY infrastructure/db/sql /app/infrastructure/db/sql
COPY data/demo05 /app/data/demo05
COPY data/verified-attractions /app/data/verified-attractions

RUN mkdir -p /tmp/adora-runtime \
    && chown -R adora:adora /app /tmp/adora-runtime

WORKDIR /app/services/api
USER adora

EXPOSE 10000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"10000\")}/api/v1/health', timeout=4)"

# Single Uvicorn worker sized for Render Free 512 MB RAM; respects Render's dynamic $PORT.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --proxy-headers --forwarded-allow-ips='*' --timeout-keep-alive 30"]
