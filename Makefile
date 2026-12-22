SHELL := /bin/bash
export PATH := /Applications/Docker.app/Contents/Resources/bin:$(PATH)

P ?= 0

.PHONY: up down fmt test check gate demo

up:
	docker compose up -d --wait

down:
	docker compose down

demo:
	uv run python -m gdelt_intel.db.migrate --target live
	uv run python scripts/load_ci_fixture.py --database-name gdelt_rag_live
	@echo "==> Starting MCP :8001 and API :8000 (Demo UI: http://localhost:8000/ui)"
	@APP_ENV=local uv run uvicorn gdelt_intel.mcp_server.app:create_default_mcp_app --factory --host 127.0.0.1 --port 8001 & MCP_PID=$$!; \
	trap "kill $$MCP_PID 2>/dev/null || true" EXIT INT TERM; \
	APP_ENV=local uv run uvicorn gdelt_intel.api.main:app --host 127.0.0.1 --port 8000

fmt:
	uv run ruff format .
	uv run ruff check --fix .

test:
	uv run pytest -q

check:
	uv run python scripts/privacy_check.py
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy --strict src evals
	uv run pytest --cov=gdelt_intel --cov-fail-under=85 -q

gate:
	bash scripts/gates/phase_$(P).sh
