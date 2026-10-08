# Project Aegis — Evidence-Grounded LLM Reliability & Observability

Project Aegis is an AI-safety inspection console that decomposes generated answers into factual claims and checks them against retrieved evidence. Its FastAPI pipeline combines remote relevance/support signals with conservative, explicit rules; a tiny frozen logistic classifier runs only as an observational shadow. A React dashboard exposes claims, evidence, provider degradation, latency, and rule/shadow disagreements. Benchmark-driven engineering informs the architecture without claiming universal truth or calibrated hallucination probabilities.

## Problem and safety principles

Self-consistency is not factuality: a model can repeat the same unsupported answer. Aegis makes evidence and uncertainty inspectable rather than equating confident generation with correctness.

- No evidence is not contradiction. Low binary entailment is not contradiction.
- Rules alone determine PASS / BLOCK / REVIEW. Shadow output cannot block.
- Ambiguous or questionable extraction requires REVIEW, even if a decomposer-introduced claim might otherwise look contradicted.
- Scores are uncalibrated diagnostics, not truth or hallucination probabilities.
- Evidence can be incomplete or wrong. PASS describes the available evidence, not universal certification.

## Frozen architecture

```mermaid
flowchart TD
    U[User] --> UI[React dashboard] --> API[FastAPI]
    API --> G[Groq generation]
    G --> X[Hybrid claim extraction]
    X --> R[Wikipedia evidence retrieval]
    R --> BGE[Remote BGE relevance]
    BGE --> BART[Remote binary BART support signal]
    BART --> D[Deterministic mismatch signals]
    D --> RULE[Authoritative rule verifier]
    RULE --> V[Production PASS / BLOCK / REVIEW]
    D -. reuse identical evidence signals .-> A[Frozen Model A: shadow only]
    A --> T[Shadow comparison telemetry]
    V --> UI
    T --> UI
```

STANDARD extraction uses high-coverage Baseline-style decomposition for self-contained answers. CONTEXTUAL extraction is an exceptional path for short/elliptical answers such as `1889`: with `When did the Eiffel Tower open?`, it can reconstruct `The Eiffel Tower opened in 1889.` Only explicit prompt + answer content may be used; background knowledge is forbidden. Ambiguous yes/no questions cannot be reconstructed safely and require review. The hybrid is frozen; V1 and full V2 were not retained as general extraction policies.

Evidence is retrieved through the fixed Wikipedia Action API, not arbitrary URLs. `BAAI/bge-small-en-v1.5` provides remote embedding relevance. `facebook/bart-large-mnli` provides binary evidence support via the shared HF zero-shot adapter: neutral is excluded by that provider mode, so low support alone cannot prove contradiction. Deterministic conflicts and the existing rules determine claim states: SUPPORTED, CONTRADICTED, or INSUFFICIENT_EVIDENCE.

## Why Model A stays shadow-only

The SciFact-trained multiclass logistic regression is frozen at contradiction threshold **0.70**, with `score_is_calibrated=false`. It reuses already computed evidence features and adds no remote calls. Optional shadow loading validates the internal artifact hash, schema/order, classes, training hash, threshold, and scikit-learn version. Missing/corrupt/incompatible artifacts degrade diagnostics; rules continue unchanged.

| Frozen evaluation | Macro F1 | Contradiction precision | Contradiction recall | False contradiction |
| --- | ---: | ---: | ---: | ---: |
| SciFact selected training-fold operating point, 809 records | 65.67% | 69.79% | 38.73% | 4.56% |
| FEVER A, 200 claims with gold evidence | 59.67% | 90.00% | 18.00% | 2.00% |

FEVER A accuracy was 53%, support recall 88%, and abstention 41.5%. The model is **domain-sensitive; keep shadow-only**. Weak contradiction transfer, possible dataset shortcuts, and uncalibrated scores preclude decision authority. SciFact rules had 0% contradiction recall in the inspected development comparison; that is a different sample/protocol, not a directly controlled improvement estimate.

The claim-extraction experiments also favored coverage over superficially improved lexical precision: V1/full V2 lost too many asserted facts. The 40-case **assistant qualitative audit**, not independent human validation, rated Baseline useful coverage 100%, versus V1 85% and V2 92.5%; complete coverage was 92.5%, 67.5%, and 52.5%. V2's narrow short-answer capability was retained. See [evaluation methodology and results](docs/EVALUATION.md); lexical matching is not semantic accuracy.

## Repository map

| Location | Purpose |
| --- | --- |
| `backend/app/` | Serving pipeline, frozen extraction/rules, remote adapters, observational shadow |
| `frontend/src/` | Dashboard, optional diagnostics, bounded local browser history |
| `backend/tests/` | Offline unit and production-pipeline integration tests |
| `backend/benchmarks/`, `backend/scripts/` | Reproducible research adapters/runners; not request handlers |
| `backend/benchmark_results/` | Selected aggregate reports, metrics, metadata, and trusted frozen Model A; raw predictions, audit rows, and downloaded data stay local |
| `docs/` | Evaluation, configuration/security, deployment, measured release validation |
| `LIVE_INTEGRATION.md`, `VERIFICATION.md` | Historical records, superseded by current docs |

No active TDA or semantic-entropy implementation remains. `app/research.py` and its coefficient-training scripts are legacy optional binary risk-ranking research, not frozen Model A; leave `RISK_MODEL_PATH` empty. Historical scripts/results are retained rather than deleted. [License notes](LICENSE_NOTES.md) explain that a project distribution license has not yet been selected.

## Local setup and running

Use **Python 3.13.13** for the pinned environment and **Node 24**. Commands below are PowerShell, from the repository root. Never overwrite an existing `.env`.

Backend terminal:

```powershell
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-runtime-lock.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Edit backend/.env: GROQ_API_KEY, HF_TOKEN, and a real WIKIMEDIA_USER_AGENT contact.
.venv/Scripts/python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend terminal, from repository root:

```powershell
cd frontend
npm ci
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# VITE_API_BASE_URL=http://localhost:8000
npm run dev
```

Open http://localhost:5173; API docs are http://localhost:8000/docs. On Linux/macOS replace `.venv/Scripts/python` with `.venv/bin/python` and use `cp` to copy missing env files. Stop both processes with Ctrl+C.

Keys are needed for live inference, not boot or offline tests. Missing Groq configuration returns a controlled 503. Wikimedia 403 in this development environment currently prevents independently retrieved live verification; such requests return REVIEW, not fabricated results. No paid endpoint, local neural weights, GPU, PyTorch, Transformers, or extra LLM judge is required.

### Optional shadow mode

Default/deployment mode is `off`. To enable the frozen observational model, install `requirements-shadow.txt` and explicitly set `AEGIS_LEARNED_VERIFIER_MODE=shadow`. The checked-in trusted `model_a_frozen.joblib` is at the default repository-relative `AEGIS_LEARNED_MODEL_PATH` in `.env.example`; its integrity and schema are validated before use. Do not train/recreate it during setup or load arbitrary user models. The additional library RSS matters more than the 3,469-byte artifact.

### Configuration and API

`backend/.env.example` is authoritative; [configuration and security](docs/SECURITY.md) documents every setting. Backend secrets must never appear in frontend `VITE_` variables. `VITE_API_BASE_URL` is the frontend's only backend-location setting and is public/build-time.

`POST /api/guardrail/inspect` accepts a prompt (1–6,000 chars), finite numeric threshold [0,1], and optional context (up to 12,000 chars). Unknown fields are rejected. Response includes `primary_response`, authoritative `verdict`, claims/evidence, reasons, and telemetry; per-claim shadow fields are optional. User context is not independent evidence. Body size is capped at 80 KB; upstream JSON at 2 MB.

```json
{"prompt":"Who discovered penicillin?","threshold":0.75,"context":null}
```

`GET /api/health` is a cheap liveness/configuration check, not an inference probe. Top-level `configured` means credentials exist, not that providers work. `provider_observations` separately records timestamped, process-local healthy/degraded/unavailable results from actual requests; missing observations mean not yet observed. Old observations can be stale. OpenAPI is available at `/openapi.json` and `/docs`; there is no public secret/config dump route.

## Testing

Install the complete pinned offline-validation environment with `backend/requirements-lock.txt` (includes test/research dependencies). Runtime deployment uses only `requirements-runtime-lock.txt`; optional shadow uses `requirements-shadow.txt`.

```powershell
cd backend
.venv/Scripts/python -m pip install -r requirements-lock.txt
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m ruff format --check .
.venv/Scripts/python -m pip check
```

From `frontend`: `npm run lint`, `npm test`, `npm run build`, and `npm audit --omit=dev`. Tests use mocked provider signals, not live inference. Production-pipeline tests explicitly prove shadow disagreements never change PASS/BLOCK/REVIEW. [Release validation](docs/RELEASE_VALIDATION.md) records actual commands, live degradation, browser checks, timings, and remaining blockers.

## Deployment

Primary path: **Render backend + Vercel frontend**, no Docker required. [Exact deployment steps](docs/DEPLOYMENT.md) cover locked installs, Python/Node versions, health path, explicit CORS, credentials, contact, and optional shadow provisioning. The default deploy is rules-only with shadow off. Configuration is validated locally; no hosted deployment was created in this pass.

Interactive latency depends on external providers; there is no guaranteed sub-second SLA. The historical integrated shadow probe measured ~1.37 ms local overhead, whereas FEVER supplied-evidence total latency was p50 2.78 s / p95 25.76 s. These are different workloads. Observed optional-shadow development RSS was ~124 MiB, below the <1 GB target; production concurrency memory has not been load-tested.

## Limitations and future work

Wikimedia may reject environments. Provider quotas, cold starts, and timeouts dominate latency. Binary BART cannot distinguish contradiction from neutrality by itself; rule contradiction coverage is weak. Model A's FEVER contradiction recall is 18%; it is uncalibrated and domain-sensitive. Claim extraction/routing and coverage remain heuristic, and evidence can be misleading. History stores complete inspections locally, unencrypted, capped at 100 entries; clear it on shared devices.

Future work, **not completed functionality**: a vetted alternative retrieval provider, true three-way remote NLI, separately designed cross-domain training/calibration on independent data, independent human extraction review, provider redundancy, and enterprise-document evidence. The next operational step is a controlled deployment/provider-access check, not another experiment or automatic model promotion.
