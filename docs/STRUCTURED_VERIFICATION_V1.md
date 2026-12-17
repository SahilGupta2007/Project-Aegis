# Structured Fact Verification v1

An opt-in, local development capability checks atomic claims against exact Wikidata entity/property/value statements. The original rule verifier still determines production PASS/BLOCK/REVIEW. This component returns separate `STRUCTURED_*` and combined `EXPERIMENTAL_*` diagnostics.

## Run it

Set only in ignored `backend/.env`:

```env
BACKEND_ENV=development
AEGIS_STRUCTURED_VERIFICATION_ENABLED=true
# Needed only for the optional existing NLI comparison:
AEGIS_LOCAL_NLI_ENABLED=true
AEGIS_EMBEDDING_PROVIDER=cloudflare
```

Use the existing legitimate `WIKIMEDIA_USER_AGENT`. Pure structured claim checks need no inference credentials. From two PowerShell terminals at the repository root:

```powershell
cd backend
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173/` and find **Structured Fact Verification**. Enter an atomic claim and choose **Verify claim with Wikidata**. This does not call Groq. If the name is ambiguous, choose the intended item using its QID and description, then verify again. The linked claim remains editable. Both label/alias and QID are checked against Wikidata; selecting an ID cannot silently substitute an unrelated entity.

![Actual local dashboard statement verification](figures/structured_verification.png)

Use **Use in structured verifier** on an existing experimental NLI claim, or reuse a production-extracted claim. **Generate and verify question** explicitly invokes the frozen Groq generation/extraction path once. The optional comparison checkbox runs the existing Wikipedia/Cloudflare/local ONNX path; it has its own free-tier limits. Method disagreement causes an experimental insufficient-evidence finding, with both results visible.

Endpoint: `POST /api/experimental/inspect-structured`.

```json
{"claims":["Pride and Prejudice [Q170583] was written by Jane Austen [Q36322]."],"use_nli_fallback":false}
```

Alternatively provide `prompt`, not both. `compare_nli=true` compares all claims; `use_nli_fallback=true` alone runs NLI only for unresolved structured claims. The feature flag defaults false; the route additionally requires development environment, loopback client, and localhost/loopback Host. Production builds omit the card. Keep the backend bound to loopback.

## Supported semantics

| Property | Supported English patterns | Exact comparison |
| --- | --- | --- |
| P50 author | `Work was/is written by Author`; `Author wrote Work`; explicit `not` | Work's author QID equals resolved author QID |
| P36 capital | `City is a/the capital of Territory`; `City was ... in YYYY`; explicit `not` | Territory's capital QID equals resolved city QID |
| P1619 official opening | `Place [was] [officially] opened in YYYY` or `on YYYY-MM-DD`; `did not open` | Only official-opening time statements, Gregorian precision at least as fine as requested |

Queries, hedges, unrecognized mappings, uncertain entities, unsupported qualifiers, coarse/uncertain dates, missing properties, and conflicts abstain. This parser does not claim broad natural-language understanding. Inception, completion, construction, publication, and exhibition dates are never substituted for P1619. P61 discovery/invention is deliberately outside v1.

Multiple authors or capitals are allowed. P36 current queries use applicable preferred statements when available; explicit historical years require temporal scope. Start/end/point-in-time qualifiers are inspected, transition boundaries abstain, and other meaningful qualifiers require review. Deprecated statements cannot decide. Multiple incompatible opening years abstain. Exact source statement IDs, including legacy lowercase item prefixes, are retained.

### Contradictions and the open world

Different listed values do **not** establish that a proposed additional author/capital/opening is false. Such cases return `STRUCTURED_INSUFFICIENT`, with alternatives visible. A contradiction requires an applicable explicit no-value statement, or an exact positive statement contradicting the claim's explicit negation. Missing property is never proof of falsity. This sacrifices contradiction coverage deliberately; no confidence threshold substitutes for missing semantics.

Outputs distinguish `STRUCTURED_SUPPORTED`, `STRUCTURED_CONTRADICTED`, `STRUCTURED_INSUFFICIENT`, `STRUCTURED_UNSUPPORTED_RELATION`, and `STRUCTURED_ERROR`. Statements expose rank, value, qualifiers, attached references, applicability, match status, and source link. Unreferenced statements are labelled; P143/P813-only import/retrieval records are explicitly labelled externally unreferenced. The `has_reference` flag means reference records exist, not that external evidence was verified. References are displayed but not fetched or independently validated; Wikidata agreement is not independent factual certification.

## Provider and resources

The provider uses documented read-only `wbsearchentities`, `wbgetentities`, and `wbgetclaims` on a fixed HTTPS host. Lookup is bounded to ten candidates; relation availability may narrow up to four exact candidates without consulting the claimed answer. Unresolved collisions require a user choice. Concurrency is one, requests are spaced by at least 250 ms after responses, and a process-local TTL/LRU cache holds at most 256 public responses for one hour. No private-prompt disk collection or automatic paid fallback is added. HTTP/API errors become structured errors; 429/maxlag Retry-After creates a cooldown, without indefinite retries.

MediaWiki permits interactive tasks to omit `maxlag`; the dashboard uses that documented mode. The noninteractive evaluation retains `maxlag=5`. Its benchmark-only transport now retries maxlag, HTTP 429/transient 503, timeouts and connection errors, with a single request stream, at least one second after each HTTP response, three retries per request and a cumulative 180-second backoff budget per case. Delay is `max(Retry-After, 5 * 2**retry_index) + uniform(0,1)` seconds. If limits remain unavailable, it saves progress and stops; it never reduces the server's requested wait. The existing interactive provider semantics are unchanged. This distinction does not evade HTTP limits. See the [official maxlag guidance](https://www.mediawiki.org/wiki/Manual:Maxlag_parameter), [Wikibase Action API](https://www.mediawiki.org/wiki/Wikibase/API), [Wikidata REST API overview](https://www.wikidata.org/wiki/Wikidata:REST_API), [statement semantics](https://www.wikidata.org/wiki/Help:Statements), and [ranks](https://www.wikidata.org/wiki/Help:Ranking).

No additional dependency, neural model, GPU, training, calibration, or production policy is introduced. Structured mode is independent of Cloudflare embeddings and frozen Model A. Optional NLI comparison retains all its existing limitations.

## Evidence and evaluation

See `backend/benchmark_results/structured_verification/final_report.md`. The original unlinked demos and assisted demos are separate. The final policy was replayed on the saved real API statement fixtures without new requests; this reuses validated entity choices and is not an independent entity-resolution test.

The 30-case sample and reference labels were authored before verifier execution. Labels are developer-authored with cited factual bases, not independent human annotations. Batch evaluation is resumable:

```powershell
cd backend
.venv/Scripts/python -m scripts.run_structured_verification --resume
```

It validates sample/code hashes, preserves failed attempts, skips completed cases, caches public API responses and exact NLI signals separately, and reports no partial performance comparison. Do not change the sample or tune the verifier after inspecting its outcomes. Old initial smoke artifacts remain preserved. Raw responses, model files, and caches stay ignored; selected summaries and public statement provenance are suitable for review before a future approved publication.

## Validation sprint — 18 November 2026

**Frozen structured evaluation: 0/30 completed. Existing local NLI: 30/30 evaluated.** See the [current validation report](../backend/benchmark_results/structured_verification/evaluation_final/validation_report.md) and machine-readable `validation_summary.json` in that directory. The older `final_report.md` remains historical evidence with an appended update.

The old runner stopped on the first maxlag error and had no retry path. A fresh bounded run now made four read-only Wikidata requests and waited 36.667 seconds across three retries. All four returned HTTP 200 with an API `maxlag` error. The last response reported `Retry-After: 5`, `X-Database-Lag: 18`, effective lag 18.683 seconds, and query-service lag 1121 seconds. It stopped without automatic restart or changing endpoint, identity, maxlag or verifier semantics. This external lag still prevents a measured structured reliability result; it is not evidence that the feature is accurate or inaccurate.

The separate NLI component evaluated the original 30 claims through baseline Wikipedia retrieval, Cloudflare mean embeddings and the unchanged local ONNX policy. It produced 8 support and 2 contradiction decisions matching the developer-authored expectations, and 20 abstentions. Support recall was 8/15; contradiction recall 2/9. Two cases (s02 and s27) contained an overlength evidence pair and safely degraded without truncation. No independent human validation, structured-versus-NLI superiority, or production readiness is claimed.

No recorded **user-selected** QIDs were available for the frozen cases. User-assisted coverage/accuracy therefore remain unmeasured. Previous developer-selected demonstrations are explicitly separate. `evaluation_final/annotation_sheet.csv` contains all 30 original IDs, reference expectations and outputs; selection and review fields are blank. Fill QIDs, selector identity/time and source-level review explicitly. Report regeneration never overwrites that worksheet. Check entity identity, property, object, qualifiers, temporal applicability, statement entailment and references; matching Wikidata alone is not independent truth validation.

### Resume without repeating completed components

Run from `backend` in a later healthy Wikimedia window:

```powershell
.venv/Scripts/python -m scripts.run_structured_verification --resume --component structured
.venv/Scripts/python -m scripts.report_structured_verification
```

`--component both` is the default; `--component nli` runs only that comparison. The NLI component is already complete, so repeating its resume was verified to issue no provider requests. Public entity/statement successes are committed to SQLite immediately; failures are not cached. Response retrieval timestamps and live/cache origin are recorded. Legacy timestamps remain null. Rows and request events are flushed to disk. A truncated final JSONL write is preserved in an `.interrupted` file and removed from the active journal before resuming; earlier corruption raises an error. No completed case is recomputed. Single-process use is required; do not run two benchmark processes against these files.

### Presentation-ready demonstration without provider calls

```powershell
cd backend
.venv/Scripts/python -m scripts.report_structured_verification --demo
```

This replays the existing **saved real API fixtures**, using the frozen policy and previously developer-selected entities, with zero network requests. It does not rerun entity resolution, is not fresh live evaluation, and is not a held-out accuracy test. `evaluation_final/demonstration_fixtures.json` retains the original request IDs, values, qualifiers, references and statement URLs. Historical capture did not store retrieval timestamps; those remain null. All 13 saved statuses were reproduced unchanged: 5 support, 2 contradiction, 6 insufficient.

For a dashboard demonstration when interactive API access is available, start the local servers above, enter the following claims one at a time, and leave NLI comparison unchecked. The same cases are available in the offline fixture pack if the provider is unavailable; do not present fixtures as a fresh dashboard response.

| Demonstration | Explicitly selected claim | Saved finding |
| --- | --- | --- |
| Authorship | `Pride and Prejudice [Q170583] was written by Jane Austen [Q36322].` | SUPPORTED; exact P50 value Q36322; import-only reference records |
| Negative authorship | `Pride and Prejudice [Q170583] was not written by Jane Austen [Q36322].` | CONTRADICTED by the same positive statement |
| National capital | `Canberra [Q3114] is the capital of Australia [Q408].` | SUPPORTED; exact P36 value Q3114; external reference record |
| Country/state distinction | `Sydney [Q3130] is the capital of Australia [Q408].` then `Sydney [Q3130] is the capital of New South Wales [Q3224].` | Country claim INSUFFICIENT; state claim SUPPORTED, unreferenced statement |
| Official opening year | `The Eiffel Tower [Q243] opened in 1889.` | SUPPORTED by P1619, not inception/exposition. The two stored dates are 1889-03-31 and 1889-05-15: they agree at year precision, not on a unique opening day |
| Missing property | `Hamlet [Q41567] opened in 1600.` | INSUFFICIENT; no P1619 value established |

Expand the exact statement/source and reference records for each result. P143/P813-only records do not establish an external reference. External reference records were displayed, not independently fetched or validated. All findings remain **experimental**, with no production PASS/BLOCK authority.

**Decision:** retain the narrow assisted development tool; **NO-GO for a measured reliability release** until the frozen structured evaluation and explicit assisted selections can be evaluated. The eight-resolution benchmark target and zero-error reliability targets remain unestablished, not passed by substituting demonstrations.
