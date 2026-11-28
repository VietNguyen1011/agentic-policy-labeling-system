# Results

Evaluation on the **fixed 400-id set** (100 fraudulent / 300 legitimate). These ids were never used for prompts, few-shot examples, thresholds or baseline training. Only the binary decision is scored against the dataset label. Design context is in [DESIGN.md](DESIGN.md).

## How to read these numbers

- **Positive class** = fraudulent (gold) / VIOLATING (predicted). **NEEDS_REVIEW (NR) is counted explicitly** in a 2×3 confusion matrix and scored three ways:
  1. **NR → flagged (headline).** NR goes to a human queue, so it counts as caught. Recall = share of fraud that reaches enforcement *or* review; precision = how much of the analyst workload is fraud.
  2. **NR → not flagged.** What the system would enforce with no human queue.
  3. **NR excluded**, together with the NR rate (coverage).
- **Precision @4.8%** re-weights precision to production prevalence (the eval set is enriched to 25% fraud): `TPR·π / (TPR·π + FPR·(1−π))`, π = 0.048. Cost per 1k is also reported at the 4.8% mix, because escalation rates differ by class.
- **Accuracy is not reported.** At 4.8% prevalence, "always ALLOWED" scores 95%.
- **The dataset label is not the policy.** EMSCAD's label is "this posting was fraudulent". The policy asks "does the text meet one of five written sections?". Some fraud has clean text that meets no section; the gold–policy gap below counts it. A classifier trained on the label (the baseline) is expected to beat a policy-bound agent on gold F1.

## Systems run

| System | What | Status |
|---|---|---|
| `baseline` | TF-IDF (word 1–2 + char 3–5) + metadata flags, logistic regression, trained on the dev split (17,480 rows); threshold chosen on dev out-of-fold predictions. **A router signal and a reference point, never a labeler.** | run |
| `local` | Qwen3-8B (Q4_K_M) via Ollama, single tier, on a laptop RTX 4060 8 GB; 2 concurrent requests; run in-process (`run_eval --inline`) through the same `label_one` service the workers call | run, all 400 |
| `cascade` | Claude Haiku 5.5 → Claude Sonnet 5.5 | **not run: no API key was available in this environment.** The request shape was verified against a local stub that records what LiteLLM sends (`POST /v1/messages`, no sampling params, `cache_control` on the policy prompt, native structured output, `output_config.effort: low`) and cost accounting with cache reads was checked. Run with `make eval PROFILE=cascade`; the tables below refresh automatically. |
| `large_only` | Claude Sonnet 5.5 on everything | not run (same reason) |

The cost columns for hosted profiles come from measured token usage times `config/pricing.yaml`. Until a hosted run exists, the per-1k estimates in [DESIGN.md §4](DESIGN.md#4-cost) apply ($0.28 tier 1, $6.42 tier 2, ≈ $1.9 for the cascade at 25% escalation).

<!-- AUTO:START -->
<!-- AUTO:END -->

## Error analysis (local profile)

_Filled in from `results/run-*-local/errors.md` once the run completes._

## Prompt iteration on the dev sample (never the eval set)

One change was made before the eval run, based on 30 stratified dev-sample postings (10 fraud / 20 legit) with the local model:

| Prompt | Precision (NR flagged) | Recall (NR flagged) | F1 | NR rate | Precision / recall (NR not flagged) |
|---|---|---|---|---|---|
| v0: MATCH and INSUFFICIENT both require a quote | 1.00 | 0.40 | 0.57 | 3% | 1.00 / 0.30 |
| v1: an absence (empty field the definition names) → INSUFFICIENT with a note | 0.67 | 0.60 | 0.63 | 20% | 1.00 / 0.30 |

**Why the change.** In 5 of 10 fraud postings the model wrote "§5 NO_MATCH — no company profile provided". That contradicts §5's own definition. The model avoided MATCH because an empty field cannot be quoted. The fix is a generic evidence rule, so no section is named in the template. Under v1 it routes such postings to NEEDS_REVIEW, which is exactly what §5 yields on its own.

## Appendix — EDA (dev split)

Token sizes feed the cost model and signal lifts set the router weights. Full tables: [results/eda.md](results/eda.md).

- Text fields: mean 522 tokens, p95 1,030 (cl100k approximation). The rendered v1 system prompt is ~1,150 tokens, identical per version, so it is cached.
- Fraud-rate lift: money-per-period pattern 4.1×, empty company profile 3.7×, no logo 3.3×, fee terms 1.9×, contact tokens 1.2×. Messaging-app and money-handling terms carry no lift in EMSCAD. Missing fields are common among legitimate postings too (18–20%), so they are weak signals (guidance G3) and only feed the router.
