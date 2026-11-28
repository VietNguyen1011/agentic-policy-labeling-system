# Thin wrappers around docker compose. Every target has a plain `docker compose` equivalent
# (see README) for machines without make.
COMPOSE ?= docker compose
PROFILE ?= cascade
EXEC = $(COMPOSE) exec api

.PHONY: up up-obs down logs seed test eval demo-v2 gen-api fmt export-seed eda

up:            ## build and start everything (first start also seeds the database)
	$(COMPOSE) up --build -d
	@echo "UI: http://localhost:3000   API: http://localhost:8000/docs"

up-obs:        ## same, plus Jaeger (traces at http://localhost:16686)
	OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4317 $(COMPOSE) --profile obs up --build -d
	@echo "Jaeger: http://localhost:16686"

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f api worker-realtime worker-bulk

seed:          ## load dataset, build dev sample, train baseline, seed policy v1
	$(EXEC) python -m scripts.seed

test:          ## backend pytest (inside the api container, against Postgres)
	$(EXEC) python -m pytest

eval:          ## make eval PROFILE=cascade | large_only | local ; make eval BASELINE=1
ifdef BASELINE
	$(EXEC) python -m scripts.run_eval --baseline
else
	$(EXEC) python -m scripts.run_eval --profile $(PROFILE)
endif

demo-v2:       ## policy v2 demo through the API (no code change)
	$(EXEC) python -m scripts.demo_policy_v2 --api http://localhost:8000

gen-api:       ## regenerate frontend/src/lib/api-types.ts from the OpenAPI schema
	cd frontend && npx openapi-typescript http://localhost:8000/openapi.json -o src/lib/api-types.ts

export-seed:   ## export real labels to data/seed_labels.jsonl (for reviewers without keys)
	$(EXEC) python -m scripts.export_seed

eda:
	$(EXEC) python -m scripts.eda

fmt:
	cd backend && uv run ruff format . && uv run ruff check --fix .
