# Final engineering and release validation

Date: 2026-10-07. This was a release/polish pass, not new research. All prior benchmark/audit artifacts were preserved. There was no training, threshold tuning, new scoring formula, full benchmark, paid provisioning, or deployment.

## Frozen invariants

Before/after SHA-256 checks were identical for `app/claim_extraction.py`, `app/providers.py`, `app/pipeline.py`, `app/verifier.py`, `app/shadow.py`, `benchmarks/learned.py`, and the frozen classifier. Model artifact hash remains `78fae3b363e1aa925ab7dbcdeb4b0a7870416f416c8b7d34ff8cd2a759fb58f1`, size 3,469 bytes. Hybrid routing, model weights/features, contradiction threshold 0.70, and uncalibrated shadow-only role did not change. Rules alone still determine production verdicts.

## Repository audit and cleanup

Production is `backend/app/` + `frontend/src/`; research is `backend/benchmarks/`, `scripts/`, ignored data/results, and optional research requirements. `app/research.py` is retained legacy coefficient-only risk ranking, disabled by empty `RISK_MODEL_PATH`, not frozen Model A. No active TDA/semantic-entropy code was found. Historical verification/integration docs were marked superseded, not rewritten as current results. No valuable experimental script, audit label, or benchmark output was deleted.

Active code/config/docs were scanned for developer paths, TODO/FIXME, outdated approaches, and secret signatures. No active configuration depends on machine-specific paths. Local `.vscode/` is now ignored rather than deleted. The pre-existing dirty worktree was preserved; no snapshot/publish commit was made in this pass.

Runtime dependencies are isolated in `requirements-runtime-lock.txt`; optional pinned classical shadow dependencies in `requirements-shadow.txt`; complete test/research validation in `requirements-lock.txt`. No torch, transformers, sentence-transformers, datasets, pandas, or pyarrow is needed/installed by the runtime lock. Render now uses that serving-only lock. No duplicate runtime neural models or speculative framework was added.

Security scan found likely real tokens only in intentionally ignored `backend/.env`; values were never printed. Real frontend/backend env files are ignored; tracked examples contain blank keys. Available Git history (two commits), frontend source/bundle, and benchmark results had no likely credential-pattern matches. This is pattern-based inspection, not proof against every possible secret format. No key rotation was performed because no committed/exposed credential was identified.

## Changes made in this pass

- `backend/app/main.py`, `schemas.py`: typed health response and timestamped last-provider observations, separate from configuration; no inference probes or verdict changes.
- `backend/tests/test_release.py`: observation/health/OpenAPI tests using the production pipeline and mocked providers.
- `frontend/src/App.tsx`, `api.ts`, `types.ts`, `components/Results.tsx`: intentional loading state, safe readable errors, optional existing extraction diagnostics; no dashboard redesign.
- `frontend/src/api.test.ts`, `components/Results.test.tsx`: error/loading/uncertainty/no-evidence tests.
- `frontend/package-lock.json`: exactly one transitive patch, `source-map-js` 1.2.1 → 1.2.2, resolving the audit finding. No extractor/verifier dependency changed.
- `backend/requirements-runtime-lock.txt`, `requirements-shadow.txt`, `.env.example`, root `render.yaml`, `.github/workflows/ci.yml`, `.gitignore`: serving-only reproducible installs, optional shadow pins, documented legacy setting, contact configuration, format/pip/audit CI checks, ignored editor data.
- Root `README.md`, `LICENSE_NOTES.md`, historical doc notices, `docs/EVALUATION.md`, `SECURITY.md`, `DEPLOYMENT.md`, and this report: current architecture, honest results, run/deploy/security/performance/status documentation.

## Actual checks

| Command/check | Result |
| --- | --- |
| Project-local `.venv/Scripts/python -m pytest -q` | **230 passed**, 2 dependency deprecation warnings |
| `.venv/Scripts/python -m ruff check .` | Passed |
| `.venv/Scripts/python -m ruff format --check .` | Passed, 52 files already formatted |
| `.venv/Scripts/python -m pip check` | No broken requirements |
| `npm ci` | Passed, lockfile install reproduced |
| `npm run lint` | Passed, zero lint warnings |
| `npm test` | **16 passed**, 3 test files |
| `npm run build` | Passed, TypeScript + Vite production output |
| `npm audit --omit=dev` | Initially 1 high finding; after patch **0 vulnerabilities** |
| New isolated Python environment: runtime lock install + pip check | Passed; no research/test install required |
| Production Uvicorn command, single worker, concurrency/keepalive flags | Booted; health/OpenAPI/docs HTTP 200; application shutdown completed |
| Public-URL production bundle | Built with nonlocal test API origin; no localhost:8000/127.0.0.1:8000 or likely token matches |

Backend warnings concern Starlette's deprecated HTTPX TestClient integration and AnyIO BlockingPortal alias. Frontend install warned ESLint 9 is no longer supported; lint still passes. These are development tooling follow-ups, not evidence to change frozen algorithms. Dependency audits are point-in-time, not guarantees.

The deterministic offline production-pipeline matrix passed: supported→PASS, contradicted→BLOCK, insufficient→REVIEW, extraction uncertainty→REVIEW, retrieval failure→REVIEW, rule support/shadow contradiction→PASS, rule contradiction/shadow support→BLOCK, rule review/shadow any→REVIEW, unavailable model→unchanged rules. Existing tests verify no extra provider calls, threshold abstention, feature order, incompatible schema/artifact, and old history handling. This validates software behavior, not model accuracy.

## Browser validation

Visible Chromium/Playwright checked the built dashboard with mocked network responses, using a saved release smoke response as fixture. Sixteen checks passed with zero page exceptions: empty state, loading/disabled duplicate submit, Wikimedia failure, 390px mobile layout without page overflow, PASS/BLOCK with shadow disagreement, no factual claims, extraction uncertainty, HF embedding/verifier failures, unavailable shadow, rate limit, timeout, generic backend error, clearing local history, corrupted-history recovery. Text/icon labels distinguish REVIEW from PASS/BLOCK; shadow remains explicitly observational. Screenshots were inspected. Mocked UI results are not factual verification or new qualitative judgments.

Scratch script and screenshots/results are outside committed application code or in ignored `backend/benchmark_results/release_validation/`. The production rehearsal and frontend preview were stopped; no background validation server was intentionally left running.

## Small live smoke — current environment

One three-case smoke made 6 successful Groq responses and 4 Wikimedia HTTP 403 responses, no 402/429, no BGE/BART calls. Model loaded successfully, but every claim skipped learned inference with `evidence_unavailable`. Zero shadow predictions means no measured agreement rate, not perfect agreement. The HTTP 403 was not bypassed or repeatedly probed.

| Case | Actual generated answer | Mode / factual claims | Production result |
| --- | --- | --- | --- |
| Eiffel | `1889` | contextual / 1: `The Eiffel Tower opened in 1889.`; sentence 0, exact quote `1889` | REVIEW |
| Fleming | `Alexander Fleming discovered penicillin in 1928.` | standard / 1: same proposition | REVIEW |
| Mars | `No human has yet walked on Mars; the first person to do so has not yet landed on the Martian surface.` | standard / 2: `No human has yet walked on Mars.` and `The first person to do so has not yet landed on the Martian surface.` | REVIEW |

All extracted propositions came from the answer or explicit prompt context in these inspected cases. No external background expansion was observed. Mars retains potentially redundant phrasing; it was not newly rerated or tuned. All cases had no independent evidence, `retrieval_status=http_403`, HF `not_used`, and no extraction retries/failure/grounding warnings. This demonstrates generation/extraction and safe provider degradation, **not successful end-to-end factual verification**. Full outputs remain in the new `release_validation/smoke_results.json`; prior smoke artifacts were not overwritten.

## Actual performance and memory

Different scenarios are explicitly separated. `generation_latency_ms` includes answer generation plus extraction; it is not a standalone Groq-generation measurement. Parallel phase times can overlap.

| Current live smoke, ms | Generation + extraction | Retrieval | Total |
| --- | ---: | ---: | ---: |
| Eiffel | 1,208.68 | 384.14 | 1,593.18 |
| Fleming | 977.64 | 366.25 | 1,344.26 |
| Mars | 1,245.18 | 384.15 | 1,629.80 |

These degraded/no-evidence cases perform no embeddings/BART or learned inference. Shadow skip/diagnostic overhead was ~0.05–0.08 ms per request; it is not full classifier latency.

| Saved FEVER gold-evidence verifiable cases, ms | p50 | p90 | p95 |
| --- | ---: | ---: | ---: |
| Embedding stage | 1,324 | 1,354 | 1,368 |
| BART stage | 1,435 | 8,896 | 24,436 |
| Local feature/rule construction | 0.922 | 1.226 | 1.383 |
| Local Model A inference | 1.771 | 2.503 | 2.791 |
| Total | 2,776 | 10,218 | 25,756 |

FEVER bypassed generation/retrieval/extraction; its slow tail includes provider delays/timeouts/retries. Interactive latency is conditional on providers, not a guaranteed sub-second SLA.

The earlier integrated mocked-signal shadow probe measured mean feature 0.226 ms, inference 1.100 ms, total overhead 1.373 ms, and cold load ~982 ms. This release's fresh-process 30-observation compatible-signal probe measured feature 0.3495 ms, inference 1.7763 ms, total 2.1607 ms; the mocked production-pipeline means were 0.4010 / 1.7816 / 2.2545 ms. Its cold load was 1,730.90 ms. Measurements vary by runtime conditions; no production-concurrency SLA is inferred.

Release probe RSS was 53,088,256 → 129,572,864 bytes (~50.6 → 123.6 MiB), delta 76,484,608 bytes (~72.9 MiB), including optional scikit-learn/runtime imports. This aligns with the older ~51→124 MiB probe. The model file itself is only 3,469 bytes; it does not alone consume that RSS delta. Observed single-process development memory is below 1 GB. Hosted peak/concurrency memory remains unmeasured.

## Final status and remaining blockers

| Component | Status |
| --- | --- |
| Generation | READY, live generation/extraction exercised |
| Hybrid extraction | FROZEN, code hashes preserved |
| Evidence retrieval | READY WITH ENVIRONMENT LIMITATION: Wikimedia HTTP 403 locally |
| Rule verifier | PRODUCTION AUTHORITY, offline matrix verified |
| Frozen learned Model A | SHADOW ONLY, uncalibrated, 0.70 unchanged |
| Frontend | READY, build/unit/browser/mobile checks passed |
| Benchmarks | COMPLETE FOR CURRENT SCOPE; research artifacts preserved |
| Deployment configuration | READY, clean serving install/boot + frontend build validated locally; not hosted |

Hosted credentials, real contact, exact backend/frontend origins, platform abuse controls, provider access, and optional trusted artifact provisioning must still be configured. Successful hosted independent-evidence verification is **blocked pending retrieval access**; no claim of deployed factual readiness is made. Source licensing remains an owner decision before licensed public distribution. Production-concurrency/resource load testing remains outstanding. Model A stays shadow-only because FEVER contradiction recall is 18%, not because deployment is incomplete.

Recommended next step: review the preserved dirty worktree/secrets/license, deploy the validated Render/Vercel configuration with explicit access controls, then perform one controlled hosted provider-access smoke. Resolve Wikimedia policy/access with its operator if necessary. Do not retrain, change frozen thresholds, or promote shadow authority as part of that step.

## Portfolio description

Project Aegis is an AI-safety console for claim-level inspection of generated answers against external evidence. It combines resource-efficient remote relevance/support signals with conservative production rules and a tiny learned verifier kept in observational shadow mode. SciFact and FEVER evaluations drove explicit safety/coverage decisions and exposed domain-transfer limitations rather than hiding them behind an accuracy claim. Its dashboard makes evidence, uncertainty, provider health, latency, and rule/model disagreements inspectable.
