# ── Pharma Voice AI Agent ──────────────────────────────────────────────
# One command to run:  make

.PHONY: up down dev logs test clean build

# ── Docker ──────────────────────────────────────────────────────────────

up:                    ## Start everything: API + LiveKit + Agent + Frontend
	docker compose up --build -d
	@echo ""
	@echo "  API:       http://localhost:8000/health"
	@echo "  Frontend:  http://localhost:3000"
	@echo "  LiveKit:   ws://localhost:7880"
	@echo ""

down:                  ## Stop all services
	docker compose --profile '*' down

dev:                   ## Start in foreground with logs
	docker compose up --build

logs:                  ## Tail all logs
	docker compose logs -f

logs-api:              ## Tail API logs only
	docker compose logs -f api

logs-agent:            ## Tail agent worker logs only
	docker compose logs -f agent

restart:               ## Restart everything
	docker compose restart

rebuild:               ## Force rebuild all images
	docker compose build --no-cache && docker compose up -d

# ── Testing ─────────────────────────────────────────────────────────────

test:                  ## Run test suite in the API container
	docker compose run --rm --no-deps api python3 -m pytest tests/test_core.py -v --tb=short

eval:                  ## Run voice evaluation scenarios
	docker compose run --rm --no-deps api python3 evals/voice_eval.py

# ── Data ────────────────────────────────────────────────────────────────

setup-data:            ## Seed SQLite DB and ChromaDB
	docker compose run --rm --no-deps api python3 setup_data.py
	docker compose run --rm --no-deps api python3 -c "from app.rag_engine import ingest; ingest(force=True)"

# ── Shells ──────────────────────────────────────────────────────────────

shell-api:             ## Open a shell in the API container
	docker compose exec api bash

shell-agent:           ## Open a shell in the agent container
	docker compose exec agent bash

# ── Cleanup ──────────────────────────────────────────────────────────────

clean:                 ## Nuke everything: containers, volumes, images
	docker compose --profile '*' down -v --rmi all 2>/dev/null || true
	rm -rf data/chroma_db/ audit_logs/*.jsonl

# ── External services (optional) ─────────────────────────────────────────

external:              ## Start with external ChromaDB + Postgres
	docker compose --profile external up -d chromadb postgres

# ── Local (no Docker) ────────────────────────────────────────────────────

local:                 ## Run API locally with venv
	./venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

local-test:            ## Run tests locally
	./venv/bin/python -m pytest tests/test_core.py -v --tb=short

local-eval:            ## Run voice eval locally
	./venv/bin/python evals/voice_eval.py

# ── Help ─────────────────────────────────────────────────────────────────

help:                  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' Makefile | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

.DEFAULT_GOAL := up
