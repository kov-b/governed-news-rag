SHELL := /bin/bash
SPLIT ?= dev

.PHONY: setup up down demo demo-data test check check-page data eval-search access eval

setup:
	uv sync --frozen
	@[ -f .env ] || cp .env.example .env

up: setup
	docker compose up -d --wait
	uv run python -m gdelt_intel.db.migrate --target both

down:
	docker compose down

# What the public demo knows. The simulated visitors use it too: python -m evals.visitors
demo-data: up
	uv run python -m scripts.build_data --demo

demo: demo-data
	@echo "==> http://localhost:8000"
	@export WARM_UP=true EVAL_REFERENCE_DATE=2026-12-13 MCP_TOKEN_TTL_SEC=3600 \
		FREE_LANE_ENABLED=true OWN_DOCUMENT_ENABLED=true SAVE_CONVERSATIONS=false; \
	uv run uvicorn gdelt_intel.mcp_server.app:create_default_mcp_app --factory --host 127.0.0.1 --port 8001 & MCP_PID=$$!; \
	trap "kill $$MCP_PID 2>/dev/null || true" EXIT INT TERM; \
	uv run uvicorn gdelt_intel.api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers

test:
	uv run pytest -q

check:
	uv run python scripts/privacy_check.py
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy --strict src evals onboarding scripts examples
	uv run python scripts/claims.py verify README.md SECURITY.md docs/*.md examples/*/*.md
	uv run pytest --cov=gdelt_intel --cov-fail-under=85 -q
	$(MAKE) check-page

# The page: types, style, and what happens in a real browser. Needs Node 22.
check-page:
	npm ci --silent --no-fund
	npm run check
	npx playwright install --only-shell chromium
	npm test

# The evaluation. These three need no key and cost nothing.
data: up
	uv run python -m scripts.build_data

eval-search:
	uv run python -m evals.run --split $(SPLIT) --search-only

access:
	uv run python -m evals.access

# This one calls Claude and costs money. It stops at six dollars.
eval:
	uv run python -m evals.run --split $(SPLIT)
