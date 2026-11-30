# Agentic Policy Labeling System

An LLM agent that labels job postings against a **versioned, editable policy**, with verbatim evidence for every decision. It comes with an API, an analyst UI, an evaluation on the fixed 400-id set, and a policy-change demo that needs no code change.

- **[DESIGN.md](DESIGN.md)**: Part A, the production design (architecture, scaling, cost, agent design, evaluation, decision log)
- **[RESULTS.md](RESULTS.md)**: eval metrics, cost and latency, error analysis

## Quick start

Requires Docker. No API key is needed to start: real labels produced with the local model are pre-loaded, and the `fake` profile labels offline.

```bash
cp .env.example .env          # optionally add ANTHROPIC_API_KEY; set MODEL_PROFILE=fake to click around without a key
docker compose up --build     # or: make up
```

- UI: <http://localhost:3000> · API docs: <http://localhost:8000/docs>
- The first start also runs the one-off `seed` service. It downloads the dataset from Hugging Face, loads the 17,880 postings, imports the pre-computed labels (`data/seed_labels.jsonl`: the 400-id eval run and the dev-sample runs of the local model, so the inbox and the eval page show real results without any API key), then trains the baseline classifier (a few minutes, in the background).

| Task | make | plain docker compose |
|---|---|---|
| Start everything | `make up` | `docker compose up --build -d` |
| Start with tracing (Jaeger at :16686) | `make up-obs` | `OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4317 docker compose --profile obs up --build -d` |
| Seed again (dataset, dev sample, baseline, policy v1) | `make seed` | `docker compose exec api python -m scripts.seed` |
| Backend tests | `make test` | `docker compose exec api python -m pytest` |
| Evaluation on the 400 ids | `make eval PROFILE=cascade` | `docker compose exec api python -m scripts.run_eval --profile cascade` |
| Baseline classifier eval | `make eval BASELINE=1` | `docker compose exec api python -m scripts.run_eval --baseline` |
| Policy v2 demo | `make demo-v2` | `docker compose exec api python -m scripts.demo_policy_v2` |
| Debug one posting | | `docker compose exec api python -m app.agent.cli --job-id 1234 --profile cascade` |
| Regenerate the UI's API types | `make gen-api` | `cd frontend && npm run gen:api` |

## Model profiles (`config/models.yaml`)

| Profile | Models | Needs |
|---|---|---|
| `cascade` (default) | Claude Haiku 5.5 → escalate to Claude Sonnet 5.5 | `ANTHROPIC_API_KEY` |
| `large_only` | Claude Sonnet 5.5 on everything | `ANTHROPIC_API_KEY` |
| `local` | Qwen3-8B via Ollama, single tier | Ollama with `qwen3:8b` (`OLLAMA_API_BASE`) |
| `fake` | scripted offline model (tests, UI walkthrough) | nothing |

Switching provider is configuration only: model ids are LiteLLM strings (`bedrock/...`, `openai/...`, `ollama_chat/...`).

**Local model.** A host-installed Ollama with a GPU is much faster than Ollama inside Docker: `ollama pull qwen3:8b`, then set `OLLAMA_API_BASE=http://host.docker.internal:11434`. For Ollama in Docker, use `docker compose --profile local up` with `OLLAMA_API_BASE=http://ollama:11434`, then `docker compose exec ollama ollama pull qwen3:8b`.

## The policy-change demo

```bash
make demo-v2      # add `--profile local` or `--profile fake` to choose the model
```

Using only the public API, the script:
1. labels the demo set (dev-split postings with MLM wording, plus controls) under v1;
2. creates a draft from `policies/recruitment_fraud_v2.yaml`, which adds **§6 Recruitment-based earnings (MLM)**;
3. prints the structural diff and the rendered-prompt diff;
4. publishes v2 with `relabel=affected`;
5. prints the before → after table with the §6 evidence.

`git diff --stat` stays empty throughout. A recorded run with the local model, including what changed and what did not, is in [RESULTS.md](RESULTS.md#policy-change-demo-v1--v2-local-model). In step 4 the re-label is scoped by the diff. Because v2 only *adds* a section, each posting gets one short single-section question, and only postings that come back MATCH or INSUFFICIENT get a full re-label. Everything else keeps its v1 section results. The same flow is clickable in the UI: **Policies → Paste YAML… → Preview prompt / Dry run → Publish**. To repeat the demo, run `make demo-v2` with `--reset` (re-activates v1 first).

How re-labeling works for other kinds of change (rule-only changes cost nothing, changed sections get a scoped re-run, and so on) is described in [DESIGN.md §5.5](DESIGN.md#55-re-labeling-after-a-policy-change-relabel_servicepy).

## Repository map

```
policies/            policy documents (v1, v2 demo) — data, not code
config/              models.yaml (profiles) · pricing.yaml · labeling.yaml (thresholds, router)
data/                eval_ids.txt (fixed) · dev_sample_ids.txt · demo_v2_ids.txt · seed_labels.jsonl
backend/app/agent/   the labeling agent: pure library (no DB / HTTP / framework imports)
  pipeline.py          normalize → signals → baseline → tier-1 → verify → decide → route → tier-2
  evidence.py          the only producer of evidence: verbatim spans or nothing
  decide.py            policy decision rules, generic (no section ids in code)
  prompts/*.j2         templates that only loop over what the policy provides
backend/app/         api/ (FastAPI) · services/ · workers/ (Celery) · eval/ · baseline/ · models/
backend/scripts/     load_dataset, build_dev_sample, train_baseline, run_eval, dev_eval, demo_policy_v2, eda
backend/tests/       evidence, decide, policy schema, metrics, no-leakage, baseline, pipeline (FakeLLM), telemetry, API
frontend/            Next.js analyst UI (inbox, decision view, policy editor, evaluation, runs)
results/             eval artifacts per run (metrics.json, predictions.jsonl, errors.md)
```

## Development without Docker for the backend

```bash
docker compose up -d postgres redis
cd backend && uv sync
uv run alembic upgrade head && uv run python -m scripts.seed
uv run pytest
uv run uvicorn app.main:app --reload            # API on :8000 (Celery eager mode: CELERY_EAGER=true)
cd ../frontend && npm install && npm run dev    # UI on :3000
```

## Rules this codebase keeps

- The 400 eval ids are used only by `scripts/run_eval.py`; the API refuses them for ad-hoc labeling (enforced by `tests/test_no_leakage.py`).
- The label comes from the LLM agent. The baseline classifier and keyword signals only route between tiers.
- Every evidence string is a substring of the stored posting.
- A system error is `status=FAILED` with no label, never a silent NEEDS_REVIEW.
- No secrets in the repo: keys come from the environment (`.env` is git-ignored).
