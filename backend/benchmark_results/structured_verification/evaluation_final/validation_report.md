# Structured verification validation — 18 November 2026

**Structured benchmark: 0/30 completed. Local NLI comparison: 30/30 evaluated.**

The frozen sample and verifier implementation hashes still match their original metadata. No claims, reference expectations, entity candidates, relation mappings, model weights, thresholds, retrieval strategy or production decision policy changed. The saved labels are developer-authored reference expectations, not independent human annotations.

## Why structured evaluation remains incomplete

The original runner stopped at its first API error, without any retry. The new benchmark-only transport made a genuinely fresh attempt: four serialized Wikidata requests, three retries and **36.6667 seconds** of backoff. All four returned **HTTP 200 with API error `maxlag`**, rather than HTTP 429. Last observed metadata:

```json
{
  "Retry-After": "5",
  "X-Database-Lag": "18",
  "error.code": "maxlag",
  "error.type": "wikibase-queryservice",
  "error.host": "wdqs1012",
  "error.lag": 18.683333333333334,
  "error.queryserviceLag": 1121
}
```

Requests retained `maxlag=5`, the original fixed HTTPS Action API endpoint, and configured User-Agent. The runner stopped after the retry bound, persisted the attempt, and was not restarted against Wikidata. One structured case was attempted; 29 remain unattempted. This is sustained provider-declared query-service lag, not a model failure or demonstrated IP restriction.

The transport allows three retries per request and at most 180 seconds of cumulative backoff per case, with exponential backoff, positive jitter, and Retry-After as a minimum. Requests are serialized with at least one second after HTTP completion. Successful public responses and retrieval timestamps are persisted immediately; errors are not cached. Existing cached entries without timestamps remain explicitly unknown. Completed components are reused independently. Interrupted final JSONL fragments are preserved separately; earlier corruption raises rather than hiding data loss. Single-process use is required.

## Automatic versus assisted

| Measurement | Automatic, frozen 30 | User-assisted, frozen 30 |
| --- | --- | --- |
| Total | 30 | 30 |
| Syntactically eligible | 27 | 27 |
| Successfully evaluated | 0 | 0 |
| Resolved decisions / target | 0/30 | Not evaluated |
| Correct supports / contradictions | Not measurable | Not measurable |
| Support / contradiction precision | Not measurable | Not measurable |
| False support / false contradiction | Not measurable | Not measurable |
| Accuracy | Not measurable | Not measurable |
| Provider errors | 1 attempted case, four maxlag responses | Not evaluated |
| Insufficient / unsupported / ambiguous findings | Not measurable: provider failure is not abstention | Not evaluated |

No explicitly recorded user-selected QIDs for these 30 cases were found or supplied. Developer-selected QIDs from older demonstrations were not substituted. `annotation_sheet.csv` preserves all 30 IDs, source expectations and available outputs, with blank selector/QID/time and human-review fields. No human labels were generated. `case_results.json` distinguishes unattempted structured cases from actual provider errors and includes the complete local-NLI evidence traces.

## Existing local NLI on the identical claims

This component reused the unchanged baseline Wikipedia retrieval, Cloudflare BGE mean embeddings, pinned quantized ONNX model and 0.60/0.98/0.30 experimental policy. No Groq or hosted Hugging Face inference was called. The original s01 NLI result was reused; s02 and s27 contained overlength evidence pairs and safely abstained without truncation. They count as evaluated operational outcomes, not successful inference on those particular pairs.

| Metric | All 30 | Eligible subset, 27 |
| --- | --- | --- |
| Resolved decisions | 10/30 (33.3%) | 10/27 (37.0%) |
| Correct support predictions | 8/8 | 8/8 |
| Correct contradiction predictions | 2/2 | 2/2 |
| Support precision | 100% (8/8) | 100% (8/8) |
| Contradiction precision | 100% (2/2) | 100% (2/2) |
| Support recall | 53.3% (8/15) | 53.3% (8/15) |
| Contradiction recall | 22.2% (2/9) | 22.2% (2/9) |
| False supports / contradictions against reference expectations | 0 / 0 | 0 / 0 |
| Abstentions | 20/30 (66.7%) | 17/27 (63.0%) |
| Reference-label matches | 16/30 (53.3%) | 13/27 (48.1%) |

These are descriptive results on a small deterministic diagnostic set. Expected insufficient labels sometimes encode ambiguity/unsupported relation scope rather than factual falsity. Agreement with these expectations is not independent factual certification. The two decisive contradiction observations are especially too few for a broad precision claim. There is **no measurable structured-versus-NLI or combined-workflow reliability comparison yet**. Structured statements and independently retrieved prose also have different evidence conditions.

## Reproducible saved demonstrations

All **13** existing assisted real-API fixtures were replayed offline through the unchanged structured policy: **5 supported, 2 contradicted, 6 insufficient**, with no changed status and zero network calls. These reuse developer-selected identities, do not retest automatic resolution, and do not count toward the 30-case benchmark. Historical retrieval timestamps were not captured and remain null; original request IDs, statement IDs, QIDs, qualifiers and URLs are retained in `demonstration_fixtures.json`.

| Demonstration | Saved finding | Exact statement basis / caveat |
| --- | --- | --- |
| Pride and Prejudice written by Jane Austen | SUPPORTED | [Q170583 P50](https://www.wikidata.org/wiki/Q170583#q170583-B75E4AC3-63D2-446B-80A6-A9E358FEAC48) → Q36322; P143-only reference records, externally unreferenced |
| Same work **not** written by Austen | CONTRADICTED | Same positive P50 statement contradicts explicit negation |
| Canberra capital of Australia | SUPPORTED | [Q408 P36](https://www.wikidata.org/wiki/Q408#q408-0A27874B-64AE-4798-A26A-1CC6011516BF) → Q3114; external reference record present |
| Sydney capital of Australia | INSUFFICIENT | No matching current Q408 P36 value; no closed-world contradiction |
| Sydney capital of New South Wales | SUPPORTED | [Q3224 P36](https://www.wikidata.org/wiki/Q3224#q3224-56A3E4C6-33C4-4215-9377-83030324561F) → Q3130; unreferenced |
| Eiffel Tower opened in 1889 | SUPPORTED at year precision | [Q243 P1619](https://www.wikidata.org/wiki/Q243#Q243-cde015cb-4ddf-19f9-8f24-d1576c7d3e6c); two dates, 1889-03-31 and 1889-05-15, agree on year but not a unique day |
| Hamlet opened in 1600 | INSUFFICIENT | P1619 not established; no publication/inception substitution |

All decisions expose exact subject/property/value and applicability. Import-only references, no references, and external reference records are distinguished. External references were not fetched or independently checked. The Eiffel demonstration uses official-opening data, not an exposition-year paragraph, but does not establish a unique opening day. Missing values never imply falsehood. See `docs/STRUCTURED_VERIFICATION_V1.md` for offline replay and dashboard steps.

## Usage, latency and memory

New recorded activity in this sprint: **4 Wikidata reads** (all maxlag), **55 Wikipedia reads**, **29 Cloudflare embedding requests**, **3 Wikipedia response-cache hits**, **11 embedding-text cache hits**, **0 Groq**, **0 hosted Hugging Face**. Request totals sum only the latest cumulative snapshot per recorded invocation; earlier unknown history is not reconstructed. A repeat NLI resume after completion issued no provider calls.

| NLI phase | p50 ms | p95 ms |
| --- | ---: | ---: |
| Wikipedia | 1216.00 | 2171.57 |
| Cloudflare | 485.76 | 753.52 |
| Tokenization | 0.97 | 2.06 |
| ONNX inference | 73.06 | 119.95 |
| Total | 1820.93 | 3679.61 |

Distributions mix fresh calls and caches, including the previously completed s01 result. They are not cold-start service guarantees. The last NLI evaluation process had RSS **321,548,288 bytes (306.65 MiB)** and peak **461,074,432 bytes (439.71 MiB)**, below the 1 GiB local target. New blocked structured-only processing peaked at 63,385,600 bytes. No inference cost was fabricated; free-tier quotas still apply.

## Acceptance decision

**NO-GO for a measured automatic structured-verifier reliability release. Retain the functioning assisted tool in development.** The complete 30-case evaluation, eight correct structured resolutions and zero-error reliability targets remain **unestablished**. Seven decisive saved demonstrations across three relationships demonstrate capability, not held-out performance.

Next action: resume the unchanged structured component in a later healthy Wikimedia window with `.venv/Scripts/python -m scripts.run_structured_verification --resume --component structured`, then regenerate summaries with `.venv/Scripts/python -m scripts.report_structured_verification`. No local-NLI requests need repeating. Record explicit user QIDs separately before claiming assisted benchmark accuracy.

The full test/security record is `validation_verification.json`. Production verification, model weights, thresholds and dashboard semantics are unchanged. Nothing was committed, pushed or deployed.

## Verification and changed files

Backend: **396 passed, 3 expected failures, 0 failures**, one existing Starlette/AnyIO deprecation warning. Ruff check, Ruff format check (94 files), and pip check passed. Frontend: **25 tests passed**, lint and build passed; no frontend source changes were needed. The three expected failures remain the previously documented NLI exposition/opening, completion/opening and state/national-capital failure modes; they are not hidden by structured-demo successes.

New offline coverage includes maxlag/Retry-After, HTTP 429/503, timeout/connection retries, bounded stopping and cumulative wait, cache persistence across transports, interrupted partial records, valid records without a final newline, independent component resume, safe overlength abstention, precision/coverage denominators, reference classification and replay from the distributable fixture pack without ignored raw captures. Existing tests cover exact entity disambiguation, date precision, qualifiers, missing statements, contradiction eligibility and production isolation.

This sprint changed only:

- `.gitignore`
- `backend/benchmarks/structured_transport.py` (new benchmark-only transport)
- `backend/scripts/run_structured_verification.py`
- `backend/scripts/report_structured_verification.py` (new offline reporter/replay)
- `backend/tests/test_structured_transport.py` (new)
- `backend/tests/test_structured_report.py` (new)
- `docs/STRUCTURED_VERIFICATION_V1.md`
- `backend/benchmark_results/structured_verification/final_report.md` (historical report retained, current pointer added)
- In `backend/benchmark_results/structured_verification/evaluation_final/`: `predictions.jsonl`, `summary.json`, `provider_accounting.json`, `provider_accounting_history.jsonl`, `wikidata_events.jsonl`, `transport_protocol.json`, `case_results.json`, `annotation_sheet.csv`, `demonstration_fixtures.json`, `validation_summary.json`, `validation_report.md`, `validation_verification.json`.

Ignored local SQLite signal caches also gained the successful Wikipedia/Cloudflare responses. Raw attempt journals and caches remain ignored; curated public per-case results, fixture data and blank review sheets are explicitly allowed. Configured sensitive values and credential patterns were absent from the scanned new sources/results, documentation and existing `.env.example`. `backend/.env` remains ignored and was not edited. Existing unrelated working-tree changes were preserved.
