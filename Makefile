.PHONY: fmt lint typecheck test check run dry-run healthcheck

fmt:
	uv run ruff format .
	uv run ruff check --fix .

lint:
	uv run ruff format --check .
	uv run ruff check .

typecheck:
	uv run pyright

test:
	uv run pytest

check: lint typecheck test

run:
	uv run python -m opendestinies

dry-run:
	uv run python -m opendestinies --dry-run

healthcheck:
	uv run python -m opendestinies --healthcheck
