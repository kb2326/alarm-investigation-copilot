.PHONY: up down logs setup lint format test test-live sim mcp ingest retrieval backend contract frontend-dev frontend-test frontend-e2e

up:  ## build and start the whole stack (GUI on GUI_PORT, default 8081)
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

setup:
	uv sync

lint:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy

format:
	uv run ruff format .
	uv run ruff check --fix .

test:
	uv run pytest --cov=apps --cov=connectors --cov=mcp-servers --cov=rag --cov-report=term --cov-report=xml

test-live:  ## real Claude: make test-live [Q=acceptance] (costs API credit)
	uv run pytest -m live tests/live -v -s $(if $(Q),-k "$(Q)",)

sim:
	uv run python -m alarm_api_simulator

mcp:
	uv run python -m alarm_mcp

ingest:
	uv run python -m rag.ingestion

retrieval:
	uv run python -m rag.retrieval

backend:
	uv run python -m copilot

contract:
	mkdir -p var && bash scripts/contract.sh

frontend-dev:
	cd apps/frontend && npm run dev

frontend-test:
	cd apps/frontend && npm test

frontend-e2e:
	cd apps/frontend && npm run e2e
