# Common commands. Run `make help` to list them.
export PYTHONPATH := src

.PHONY: help install db up down run ingest ingest-reset evaluate test test-db lint

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

install: ## Install the app and the development tools into the current Python environment
	pip install -r requirements-dev.txt

db: ## Start only the database in Docker (port 5433)
	docker compose up -d db

up: ## Start the database and the app in Docker (http://localhost:8000)
	docker compose up --build

down: ## Stop the Docker containers
	docker compose down

run: ## Run the app locally with auto-reload (needs the database: make db)
	uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

ingest: ## Load new and changed ayaat from ../content into the database
	python -m rag_pipeline.ingest_tadabbur

ingest-reset: ## Drop the table and embed every ayah again
	python -m rag_pipeline.ingest_tadabbur --reset

evaluate: ## Measure the search on eval/questions.jsonl (needs the database and Ollama)
	python -m rag_pipeline.evaluate

test: ## Run the unit tests (no database, no network, no API keys needed)
	pytest

test-db: ## Run the database tests against a throwaway database called rag_test
	RAG_TEST_DATABASE=1 pytest -m integration

lint: ## Check code style
	ruff check .
