.PHONY: setup lint format test sim mcp contract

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
	uv run pytest --cov=apps --cov=connectors --cov=mcp-servers --cov-report=term --cov-report=xml

sim:
	uv run python -m alarm_api_simulator

mcp:
	uv run python -m alarm_mcp

contract:
	mkdir -p var && bash scripts/contract.sh
