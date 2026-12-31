# syntax=docker/dockerfile:1.7
#
# The public demo in one container: PostgreSQL with the demo's data already loaded, Redis, the tool
# server and the app. Nothing a visitor does is kept, so every start is the same clean start.
# docs/HOSTING.md says how to put it online, and what a real customer would need instead.
#
#   docker build -f deploy/Dockerfile -t governed-news-rag-demo .
#   docker run --rm -p 8080:8080 -e ANTHROPIC_API_KEY governed-news-rag-demo

FROM pgvector/pgvector:pg18@sha256:63e9cea029fb69c2afb405eadc3e39e40d0619028d7745d203c04fd3352d3f2d AS base
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin demo \
    && useradd --uid 10002 --create-home --shell /usr/sbin/nologin web \
    && useradd --uid 10003 --create-home --shell /usr/sbin/nologin tools
WORKDIR /app
ENV PATH=/app/.venv/bin:/usr/lib/postgresql/18/bin:/usr/local/bin:/usr/bin:/bin \
    PYTHONPATH=/app/src:/app \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_DIR=/opt/models \
    ORT_DISABLE_TELEMETRY=1 \
    PGDATA=/data/pg

# ---------- build: libraries, search models, and the loaded database ----------
FROM base AS build
COPY --from=astral/uv:0.11.32@sha256:df4cae8f3a96d175e2e5f992e597550000edbe78fdc2594d5cd8de1a217f504c /uv /usr/local/bin/
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_PYTHON_PREFERENCE=only-managed UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_NO_CACHE=1
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --python 3.12
# The plain way to download. The faster one (Xet) needs certificates that this slim image doesn't have.
ENV HF_HUB_DISABLE_XET=1
RUN python -c "\
from fastembed import TextEmbedding; \
from fastembed.rerank.cross_encoder import TextCrossEncoder; \
TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/opt/models'); \
TextCrossEncoder('Xenova/ms-marco-MiniLM-L-12-v2', cache_dir='/opt/models')"
COPY config ./config
COPY db ./db
COPY data ./data
COPY src ./src
COPY scripts/build_data.py ./scripts/build_data.py
COPY deploy/load.sh ./deploy/load.sh
RUN install -d -o demo -g demo /data /app/.cache && chown -R demo /opt/models
USER demo
ENV HF_HUB_OFFLINE=1
RUN deploy/load.sh

# ---------- what runs ----------
FROM base
COPY --from=redis:7-bookworm@sha256:19f8c410eb398a34e767a57c9fd37cb9fb6e8c7b34439db8e8b856d861c10669 /usr/local/bin/redis-server /usr/local/bin/
COPY --from=build /opt/python /opt/python
COPY --from=build /app/.venv /app/.venv
COPY --from=build --chown=root /opt/models /opt/models
COPY --from=build --chown=demo /data /data
COPY config ./config
COPY skills ./skills
COPY data/reference ./data/reference
COPY web ./web
COPY src ./src
COPY deploy/start.sh ./deploy/start.sh

# What makes it a public demo. The app refuses to start without the three daily limits.
ENV APP_ENV=demo \
    WARM_UP=true \
    RERANKER_REMEMBER=20000 \
    LLM_PROVIDER=anthropic \
    LLM_MODEL=claude-haiku-5-5 \
    EVAL_REFERENCE_DATE=2026-12-13 \
    API_DAILY_SPEND_LIMIT_USD=1 \
    API_DAILY_REQUEST_CAP=1000 \
    API_DAILY_VISITOR_CAP=100 \
    API_IP_RATE_LIMIT_PER_MIN=20 \
    API_IDENTITY_RATE_LIMIT_PER_MIN=600 \
    API_TENANT_RATE_LIMIT_PER_MIN=600 \
    MCP_RATE_LIMIT_PER_MIN=600 \
    API_MAX_CONCURRENT_RUNS=6 \
    API_MAX_QUEUE_DEPTH=12 \
    API_QUEUE_TIMEOUT_SEC=20 \
    API_MAX_BODY_BYTES=64000 \
    MCP_TOKEN_TTL_SEC=3600 \
    MCP_SERVER_URL=http://127.0.0.1:8001/mcp \
    OWN_DOCUMENT_ENABLED=true \
    FREE_LANE_ENABLED=true \
    API_SPEND_RESERVE_USD=0.007 \
    DB_POOL_MAX=8 \
    HF_HUB_OFFLINE=1 \
    PORT=8080
# This slim image has no list of trusted certificates, and without one Claude can't be reached.
ENV SSL_CERT_FILE=/app/.venv/lib/python3.12/site-packages/certifi/cacert.pem
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA
# start.sh gives each part a user of its own
USER root
EXPOSE 8080
STOPSIGNAL SIGTERM
ENTRYPOINT ["/app/deploy/start.sh"]
CMD []
