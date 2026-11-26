.PHONY: dev test lint build

dev:
	@echo "Run API: cd api && uv run uvicorn ayak.main:app --reload --port 8000"
	@echo "Run Web: cd web && pnpm dev"

lint:
	cd api && uv run ruff check . && uv run ruff format --check .
	cd web && pnpm biome ci . && pnpm typecheck

test:
	cd api && uv run pytest -q
	cd web && pnpm test

build:
	cd web && pnpm build
