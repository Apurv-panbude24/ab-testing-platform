RUN := uv run $(if $(wildcard .env),--env-file .env)

.PHONY: up down ingest test lint

up:
	docker compose up -d --wait

down:
	docker compose down

ingest:
	$(RUN) ab-testing ingest

test:
	$(RUN) pytest -ra

lint:
	uv run ruff check .
	uv run ruff format --check .
