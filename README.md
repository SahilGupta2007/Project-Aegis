# Project Aegis

**Evidence-Grounded LLM Reliability & Observability**

A lightweight FastAPI + React console that generates an answer, extracts atomic factual claims, retrieves external evidence, and checks each claim using remote binary entailment plus deterministic conflict rules. An existing true three-way NLI endpoint can optionally be configured. It returns **SUPPORTED**, **CONTRADICTED**, or **INSUFFICIENT_EVIDENCE**, then an overall **PASS**, **BLOCK**, or **REVIEW**.

Semantic self-consistency is insufficient: multiple generations can repeat the same error. Aegis asks whether independently retrieved passages support or contradict each claim. Embedding similarity ranks relevance; it never establishes truth. There is no LLM judge, local neural inference, stochastic-generation ensemble, or primary semantic entropy/TDA pipeline.

This repository was initialized from an empty workspace. No legacy files were removed.

See [LIVE_INTEGRATION.md](LIVE_INTEGRATION.md) for the latest executed live experiments and remaining Wikimedia access blocker; [VERIFICATION.md](VERIFICATION.md) retains earlier audit results. Credentials belong only in ignored backend configuration.

## Architecture

```mermaid
flowchart TD
    UI[React inspection console] --> API[FastAPI: validated request]
    API --> G[Groq: one structured answer + atomic claims]
    G --> C[Bound claims, filter, check lexical coverage]
    C --> W[Wikipedia: search + short plain-text extracts]
    C --> U[Optional user context: explicitly not independent]
    W --> E[Remote HF embeddings: relevance ranking]
    U --> E
    E --> N[Remote HF binary entailment / optional three-way NLI]
    N --> D[Regex value, date, entity, unit and negation diagnostics]
    D --> V[Transparent claim rules]
    V --> R[PASS / BLOCK / REVIEW + evidence + measured telemetry]
    R --> UI
    UI --> H[Browser localStorage: latest 100 inspections]
    E -. failure .-> L[Lexical ranking + degraded telemetry]
    L --> N
    N -. failure .-> I[Insufficient evidence / review]
```

One stateless backend process shares an `httpx.AsyncClient` and an outbound semaphore. Retrieval and verification calls run concurrently within the configured bounds. There is no database. Request-local embedding deduplication avoids repeated inference without retaining prompts between requests.

**Stack:** Python 3.10+ (tested locally with 3.13), FastAPI, Uvicorn, Pydantic, httpx, NumPy; React 19, TypeScript, Vite, Tailwind CSS, Lucide, Recharts. Scikit-learn is an optional research dependency, never required by the serving path.

```text
backend/
  app/config.py          Environment settings and limits
  app/schemas.py         Typed request, evidence, NLI, verdict, telemetry
  app/providers.py       Groq + HF adapters, bounded transport, parsers
  app/evidence.py        Retriever protocol, Wikipedia, user context
  app/text.py            Plain text, lexical relevance, coverage
  app/deterministic.py   Value/date/negation/entity/unit diagnostics
  app/verifier.py        Interpretable claim and response rules
  app/pipeline.py        Timed orchestration and degraded behavior
  app/research.py        Validated coefficient-only risk artifacts
  app/main.py            Lifespan, routes, request limits, logging
  tests/                 Unit and mocked integration tests
  scripts/               Feature export and future supervised training
frontend/
  src/components/        Playground, results, diagnostics, history
  src/api.ts             API URL, error handling, request deadline
  src/types.ts           API interfaces
  src/history.ts         Bounded local history and safe source links
  vercel.json            Frontend deployment configuration
render.yaml              Backend deployment blueprint
.github/workflows/ci.yml  Backend tests/lint and frontend tests/lint/build
```

## Run locally

Prerequisites: Python 3.10+ and Node 22.12+ (Node 24 used locally). The commands below are PowerShell, run from the repository root. No model weights are downloaded.

Backend:

```powershell
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Edit .env and enter your Groq and Hugging Face credentials.
.venv/Scripts/python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend, in another terminal:

```powershell
cd frontend
npm ci
Copy-Item .env.example .env
npm run dev
```

Open **http://localhost:5173**. API docs: **http://localhost:8000/docs**. On macOS/Linux use `.venv/bin/python` and `cp` instead of the Windows equivalents. Package scripts invoke Node directly to also support Windows workspace names containing `&`.

The backend starts without API keys. Health identifies missing configuration, and generation returns a controlled HTTP 503 until credentials are supplied. The dashboard does not manufacture demo results. Normal tests use mocked provider responses and need no keys.

### Environment

Only `backend/.env` may contain secrets. `.env` files are ignored. Never put a token in a `VITE_` variable: Vite embeds those values in the public bundle.

| Variable | Default / purpose |
| --- | --- |
| `GROQ_API_KEY` | Required for live answer generation |
| `GROQ_MODEL` | `openai/gpt-oss-20b`; can change to `openai/gpt-oss-120b` |
| `HF_TOKEN` | Required for shared remote embeddings and binary entailment; needs inference permission |
| `HF_EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` |
| `HF_EMBEDDING_DIMENSION` | `384`; must match configured model |
| `HF_NLI_MODEL` | `facebook/bart-large-mnli` |
| `HF_EMBEDDING_URL` | Optional operator-configured HTTPS hosted endpoint |
| `HF_NLI_URL` | Leave empty for the shared binary verifier. An existing compatible HTTPS endpoint opts into true three-way NLI; no paid endpoint is required |
| `HF_NLI_LABEL_MAP` | JSON aliases for documented model labels, e.g. `{"label_0":"contradiction","label_1":"neutral","label_2":"entailment"}` **only if your model documents this order** |
| `BACKEND_ENV` / `LOG_LEVEL` | `development` / `INFO`; sensitive text is omitted from logs in all environments |
| `ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173`; comma-separated exact origins, no wildcard |
| `REQUEST_TIMEOUT_SECONDS` | `20` per outbound call |
| `EVIDENCE_TIMEOUT_SECONDS` | `8` per Wikipedia call |
| `INSPECTION_TIMEOUT_SECONDS` | `90` whole pipeline deadline; cancels outstanding work |
| `MAX_CLAIMS` | `10`, configurable up to 12 |
| `MAX_EVIDENCE_PER_CLAIM` | `3`, configurable up to 4 |
| `MAX_CONCURRENCY` | `6` outbound calls per process |
| `MAX_ACTIVE_INSPECTIONS` | `4`; additional requests receive 429 |
| `WIKIMEDIA_USER_AGENT` | Default `ProjectAegis/0.1`; deployed instances should include a valid project contact URL or email. Legacy `WIKIPEDIA_USER_AGENT` is accepted |
| `RISK_MODEL_PATH` | Optional validated JSON coefficients from a future real training run |
| `VITE_API_BASE_URL` | Frontend only: `http://localhost:8000`, or deployed API origin |

Settings load `backend/.env` relative to the application location. Environment variables override it. Frontend changes require restarting Vite or rebuilding on Vercel. If overriding CORS, include the exact origin used to open the frontend.

## Provider contracts and availability

Groq uses `json_schema` output, with at most one fallback to `json_object` on schema/parse failure. The schema, answer length, output tokens, and claim count are bounded. Rate limits and network failures are not retried in a loop. See [Groq structured output documentation](https://console.groq.com/docs/structured-outputs).

The default HF route is `https://router.huggingface.co/hf-inference/models/{model}`. The configured embedding model returns pooled 384-dimensional vectors. The shared `facebook/bart-large-mnli` route exposes zero-shot classification. The default verifier sends evidence as `inputs`, the complete claim as the sole `candidate_labels` entry, `hypothesis_template: "{}"`, and `multi_label: true`. Its returned score is exposed only as `evidence_support_score`, with `verification_mode: "binary_entailment"` and `nli: null`.

The underlying pipeline normalizes entailment against contradiction while excluding neutral. Consequently **low entailment does not necessarily mean contradiction**, and even high support needs relevance and conflict checks. The adapter validates the returned candidate exactly and rejects malformed or non-finite scores. No neutral or contradiction probabilities are synthesized. See the [HF API contract](https://huggingface.co/docs/inference-providers/tasks/zero-shot-classification) and [official pipeline implementation](https://github.com/huggingface/transformers/blob/main/src/transformers/pipelines/zero_shot_classification.py). Controlled live experiment results are in [LIVE_INTEGRATION.md](LIVE_INTEGRATION.md); they are not a benchmark.

Only `GROQ_API_KEY` and `HF_TOKEN` are required credentials. No dedicated HF endpoint, local model weights, GPU, or additional judge is required. Shared-provider availability, free credits and quotas remain provider-controlled; no paid resources are provisioned by this application.

Embedding responses must be pooled sentence vectors, one per input, with the configured dimension. Token-level arrays are rejected instead of silently applying uncertain pooling. Vectors are normalized with NumPy and used only for cosine relevance. See [HF feature extraction](https://huggingface.co/docs/inference-providers/tasks/feature-extraction).

When `HF_NLI_URL` is explicitly configured, verification uses **true text-pair classification**, with `inputs: {text: evidence, text_pair: claim}`, and requires all three named classes with finite scores in [0,1] summing approximately to one. Unknown `LABEL_n` outputs are rejected unless the operator supplies a verified mapping. This capability remains optional. See [HF pair classification payload](https://huggingface.co/docs/inference-endpoints/supported_tasks#classifying-a-text-pair).

Wikimedia requests use the fixed `https://en.wikipedia.org/w/api.php` endpoint through the shared bounded async client, with `User-Agent: <WIKIMEDIA_USER_AGENT>` and `Accept: application/json`. Replace `YOUR_CONTACT_PLACEHOLDER` with a real project contact before deployment; no personal contact is hardcoded. See [Wikimedia's User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy). This environment still receives an explicit robot-policy 403 despite sending identification. No retries, spoofed browser identity, proxy workaround, or alternate host bypass has been added. Access must be resolved with the operator/Wikimedia; missing retrieved evidence yields REVIEW.

Operator-configured endpoints are a deployment trust boundary, not request parameters. A different provider wire format requires another implementation of `ModelProvider`; model-specific HTTP code stays in the provider module.

## Decision semantics

The baseline thresholds are explicit engineering heuristics, **not measured calibration**:

1. Relevant evidence needs lexical claim-token coverage >= 0.35, or normalized embedding cosine >= 0.55. These scores are different retrieval signals, not factual confidence probabilities.
2. Claim **SUPPORTED**: relevant retrieved evidence has support >= 0.80, no competing contradiction, no mismatch flags, and no remaining verifier failure for the claim. Binary support additionally requires lexical claim-token coverage >= 0.70; this deliberately sends some valid paraphrases to review. Multiple agreeing passages are counted, but one strong passage may suffice.
3. Claim **CONTRADICTED**: true three-way NLI contradiction >= 0.80, or (in binary mode) an aligned deterministic conflict plus support below 0.80. The strict conflict rule requires matching sentence frames after regular past-tense/quantity normalization, identical currency symbols, and a single differing numeric value/year or simple negation. Broad entity/unit flags alone cannot establish contradiction. Low support alone never establishes contradiction.
4. Competing support and contradiction, missing evidence, unknown verification results, only user context, or unresolved mismatch signals produce **INSUFFICIENT_EVIDENCE**. Insufficient evidence is not hallucination.
5. **BLOCK** takes precedence when a contradicted claim's `contradiction_strength` reaches the user's threshold. True three-way mode uses the observed contradiction score. A strict deterministic conflict uses a fixed heuristic priority of 0.90, explicitly not a model probability. All extracted factual claims are treated as material; the generator does not decide importance.
6. Otherwise provider failures, suspicious coverage, or any non-supported claim produce **REVIEW**. All supported claims produce **PASS**. No factual claims and no suspicious coverage is a non-error **PASS**, with an explicit explanation that this is not a factual certification.

Claims report supporting, contradicting, and ambiguous passage counts. Distinct source agreement counts distinct page URLs, not repeated passages from one page. Different Wikipedia pages are not necessarily editorially independent; the count is a diagnostic, not an independence guarantee. User context is returned and can receive verification, but cannot establish independent support or contradiction.

Mismatch diagnostics compare the most overlapping sentence and flag different values, dates, percentages, currencies, negation, names, and units. Equivalent spellings such as `$1,000`/`$1000` and `km`/`kilometers` are normalized. Only the stricter aligned conflict rule above can promote a binary result to contradiction. These English-oriented rules do not reliably resolve complex relations, multiple quantities, conversions, temporal qualifiers, or date-format equivalence.

Heuristic review-priority scores: supported = `1 - maximum_support`, contradicted = `contradiction_strength`, unknown = `0.50`, conflicting evidence = `0.65`. Response score is the maximum claim score. These values are for sorting the UI, **not hallucination probabilities**. `score_is_calibrated` remains false. Legacy numeric feature slots `max_entailment`, `max_contradiction`, and `max_neutral` summarize only observed true three-way results (zero when none exist); binary scores are never mapped into those slots or into `nli`.

Coverage uses declarative sentence heuristics and lexical overlap, including detection of suspiciously filtered factual claims. Low coverage or truncated claim output forces review. There is no second extraction call by default. This safeguard can miss factual omissions or flag valid paraphrases; it cannot prove extraction completeness.

## API

`GET /api/health` reports `configured` when both required provider credentials are present and `degraded` otherwise. **Configured is not healthy**: this route does not probe live provider availability.

`POST /api/guardrail/inspect`:

```json
{
  "prompt": "Who was the first person to walk on Mars?",
  "threshold": 0.75,
  "context": null
}
```

`context` is optional text, never a URL-fetch instruction. Prompts are limited to 6,000 characters; context to 12,000. Unknown fields and invalid thresholds are rejected. Interactive OpenAPI documents the full response.

Abbreviated illustrative response for a no-evidence outcome (**not a benchmark or live result**):

```json
{
  "request_id": "server-generated-uuid",
  "prompt": "Example factual question",
  "threshold": 0.75,
  "primary_response": "A generated factual answer.",
  "verdict": "REVIEW",
  "risk_score": 0.5,
  "score_is_calibrated": false,
  "risk_score_kind": "heuristic_review_priority",
  "claims": [{
    "claim_id": "claim-1",
    "text": "An extracted factual claim.",
    "status": "INSUFFICIENT_EVIDENCE",
    "risk_score": 0.5,
    "evidence": [],
    "decision_reasons": ["No evidence was retrieved; absence of evidence does not establish falsehood"]
  }],
  "summary": {"total_verifiable_claims": 1, "supported": 0, "contradicted": 0, "insufficient_evidence": 1}
}
```

The full response includes per-passage `evidence_support_score` or true `nli`, mismatch flags, strict `deterministic_conflict`, and claim passage counts. Telemetry identifies `verification_mode`, `verifier_provider`, `verifier_model`, `verifier_degraded`, `verifier_status`, `retrieval_provider`, and `retrieval_status`. `not_used` is distinct from a healthy verifier when retrieval produces no evidence. The existing `nli_latency_ms` field measures either remote verifier capability and is labeled "Verifier" in the dashboard. All phase latencies are measured wall-clock milliseconds; parallel calls overlap. Request IDs appear in JSON, structured logs, and `X-Request-ID`.

Controlled errors: 422 invalid request; 413 body >80 KB; 429 generation rate limit/service capacity; 503 missing generation configuration; 502 upstream failure/malformed output; 504 generation or whole-inspection timeout. Evidence and verifier failures usually return a successful inspection response with degraded telemetry and REVIEW, unless another claim already justifies BLOCK. No provider raw bodies, keys, or stack traces are returned.

## Development and testing

```powershell
cd backend
.venv/Scripts/python -m pytest -q
.venv/Scripts/ruff check .
# Separate terminal, from root:
cd frontend
npm run lint
npm test
npm run build
```

Tests use `httpx.MockTransport`, injected providers, and FastAPI's test client. They cover both verifier capabilities, malformed provider output, low-support neutral claims, strict conflicts, source aggregation, coverage, missing evidence, context provenance, PASS/BLOCK/REVIEW, timeouts, CORS, health, and API contracts. Frontend tests render both verifier modes and cover corrupted history, bounds, deduplication, and safe text/URLs. CI uses no credentials. Fixtures are not benchmarks.

Opt-in live checks use the normal configured remote providers. From `backend`:

```powershell
.venv/Scripts/python scripts/live_check.py --stage wikimedia
.venv/Scripts/python scripts/live_check.py --stage verifier
.venv/Scripts/python scripts/live_check.py --stage inspections
.venv/Scripts/python scripts/live_check.py --stage contradiction
```

The contradiction probe supplies a deliberately false claim directly to the verifier, retrieves evidence live, and exercises embeddings/verification only when retrieval succeeds. It never changes production generation. Resolve persistent Wikimedia 403 responses before repeating retrieval checks. Controlled verifier experiments use supplied test premises, clearly separate from independently retrieved evidence.

## Deployment

**Vercel:** import the repository, set root directory `frontend`, build `npm run build`, output `dist`, Node 24, and `VITE_API_BASE_URL=https://your-backend`. `frontend/vercel.json` supplies build output and security headers.

**Render:** use the root `render.yaml` blueprint or create a Python web service with root `backend`, build `pip install -r requirements.txt`, start:

```sh
uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1 --limit-concurrency 32 --timeout-keep-alive 5
```

**Railway:** same backend root/build/start command; set provider variables, `ALLOWED_ORIGINS` to the exact frontend origin, and health path `/api/health`. Configure a Python 3.10+ runtime and platform-provided `PORT`. Docker is unnecessary. No deployment was performed automatically.

Free-tier availability, provider charges, and cold starts depend on each host. No hard sub-second latency guarantee is made. Endpoint traffic may incur API charges. Set provider spending limits and put a public deployment behind platform authentication/rate limiting if it should not be an open API-credit proxy. The included active-request cap protects process resources; it is not per-user authentication or a distributed quota.

## Security, memory, and privacy

- No torch, transformers, TensorFlow, sentence-transformers, model files, GPU, vector database, or pandas in production dependencies.
- Six outbound requests and four active inspections by default; prompt, answer, claim, evidence, context, body, and upstream response sizes are bounded. Upstream JSON responses are capped at 2 MB.
- At most two Wikipedia calls per claim (three search hits, two bounded passages per page), one deduplicated embedding batch, and three verifier calls per claim by default. One Groq fallback is allowed. No unbounded retry or cache.
- Evidence contacts only the fixed Wikipedia API; source URLs are constructed by the adapter. Arbitrary URLs in user text are not fetched, and redirects are rejected. HF endpoint overrides are trusted server configuration.
- Exact-origin CORS, safe React text rendering, plain-text evidence, HTTPS-only clickable sources, and no `eval`, unsafe pickle, or shell execution in serving code.
- Logs omit full prompts, evidence, tokens, provider raw errors, and query-bearing HTTP client logs. Sensitive prompts still go to Groq; claim queries go to Wikipedia; claims/evidence go to HF. Review provider data handling before sending confidential information.
- Browser history stores full responses and evidence, capped at 100 entries. It is not encrypted. Storage failures are shown without losing the current inspection. Clear history on shared devices. The backend keeps no query history.
- The backend is designed for <1 GB RAM with a single worker. Memory and latency under production concurrency need deployment measurements; absence of local models is not a measured load-test guarantee. Research dependencies and datasets belong outside serving deployments.

## Research workflow

No classifier or benchmark results are shipped. To train later, collect real human-adjudicated examples and preserve source provenance and retrieval timestamps externally. Label supported claims `0`, contradicted claims `1`; omit unresolved claims rather than inventing labels.

`scripts/export_features.py` accepts JSONL records `{ "result": <full inspection>, "labels": {"claim-1": 0} }` and exports all `Features` fields plus the label.

```powershell
cd backend
.venv/Scripts/python -m pip install -r requirements-research.txt
.venv/Scripts/python scripts/export_features.py labeled-train.jsonl train.csv
.venv/Scripts/python scripts/export_features.py labeled-validation.jsonl validation.csv
.venv/Scripts/python scripts/train_calibrator.py --train train.csv --validation validation.csv --output risk-model.json
```

Split by original question/document/time **before** export to reduce leakage, preserve a third untouched test set for final evaluation, and do not tune on that test set. The script rejects identical input files and exact feature-row overlap but cannot detect paraphrases or shared-source leakage. Both classes are required in train and validation. It reports actual validation precision, recall, F1, AUROC, average precision (AUPRC summary), Brier score, and 10-bin expected calibration error. Small or biased datasets produce unreliable estimates.

The artifact is validated, bounded JSON logistic coefficients, loaded once at startup through `RISK_MODEL_PATH`; no executable serialization or sklearn serving dependency. It changes risk ranking only, never overrides evidence verdicts. Scores remain explicitly uncalibrated. Proper held-out calibration, dataset versioning, uncertainty intervals, and domain-shift evaluation are future research work.

## Known limitations and next work

Aegis verifies against **available evidence**, not universal truth. Sources may be incomplete or wrong. NLI can be confidently wrong, retrieval can find a wrong entity or stale statement, and language heuristics can miss or misalign facts. Wikipedia excerpts cover only part of a page. Extracted claims can paraphrase or omit answer content; coverage cannot prove equivalence.

The MVP uses Wikipedia and optional context. Wikidata is intentionally deferred until entity/property matching can be evaluated; there is no fabricated structured lookup. Current affairs, specialized domains, multiple languages, citations from other independent sources, source freshness, relation-aware quantity alignment, and robust prompt-injection evaluation need further work.

Highest-value next steps: configure a valid Wikimedia project contact, resolve its robot-policy access block with the operator/Wikimedia, and rerun the existing live checks. Then evaluate binary support and deterministic conflicts on an adjudicated dataset, measure retrieval recall and extraction coverage, and test production latency/memory. Calibrated classification and additional vetted retrievers remain future work. A paid or dedicated endpoint is not required for the MVP.
