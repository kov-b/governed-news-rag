# syntax=docker/dockerfile:1.7

FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.6.14 /uv /uvx /usr/local/bin/

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=0 \
    UV_LINK_MODE=copy \
    FASTEMBED_CACHE_DIR=/opt/fastembed_cache

COPY pyproject.toml uv.lock README.md ./
COPY src ./src

RUN uv sync --frozen --no-dev --no-cache --no-editable \
    && mkdir -p /opt/fastembed_cache \
    && /app/.venv/bin/python -c "\
from fastembed import TextEmbedding; \
from fastembed.rerank.cross_encoder import TextCrossEncoder; \
TextEmbedding(model_name='BAAI/bge-small-en-v1.5', cache_dir='/opt/fastembed_cache'); \
TextCrossEncoder(model_name='Xenova/ms-marco-MiniLM-L-12-v2', cache_dir='/opt/fastembed_cache')" \
    && find /app/.venv -type d -name '__pycache__' -prune -exec rm -rf {} + \
    && rm -rf /root/.cache /opt/fastembed_cache/.locks /tmp/*


FROM python:3.12-slim AS runtime

WORKDIR /app

RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/.secrets /opt/fastembed_cache

COPY --from=builder --chown=10001:10001 /app/.venv /app/.venv
COPY --from=builder --chown=10001:10001 /opt/fastembed_cache /opt/fastembed_cache
COPY --chown=10001:10001 src ./src
COPY --chown=10001:10001 config ./config
COPY --chown=10001:10001 skills ./skills
COPY --chown=10001:10001 data/reference ./data/reference
COPY --chown=10001:10001 db ./db
COPY --chown=10001:10001 web ./web
COPY --chown=10001:10001 scripts/container_entrypoint.sh ./scripts/container_entrypoint.sh

RUN chmod 0755 /app/scripts/container_entrypoint.sh \
    && chown -R 10001:10001 /app

ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONPATH="/app/src" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_DIR="/opt/fastembed_cache" \
    HF_HUB_OFFLINE=1 \
    PORT=8080

USER 10001:10001

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["/app/.venv/bin/python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8080\")}/health', timeout=3)"]

ENTRYPOINT ["/app/scripts/container_entrypoint.sh"]
CMD ["api"]
