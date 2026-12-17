# Structured verification v1: implementation and observed results

> **18 November 2026 validation update:** see [the current validation report](evaluation_final/validation_report.md). The fresh bounded Wikidata attempt still stopped on sustained maxlag (0/30 structured), while the unchanged local-NLI comparison completed 30/30. Recorded user-assisted benchmark selections remain unavailable. The rest of this document preserves the earlier implementation sprint and its measurements; do not treat its old accounting as this sprint's totals.

## Delivered feature

The local development dashboard can verify an existing atomic claim against Wikidata P50 (author), P36 (capital), or P1619 (official opening). Exact QIDs and date precision replace paragraph entailment for these checks. Ambiguous names produce candidate choices; selected IDs are validated against real labels/aliases. An optional existing NLI comparison remains separate. No production verdict authority, frozen model, or historical benchmark changed.

## Actual interactive demonstrations

The 13 initially unlinked claims all abstained (12 insufficient, one unsupported relation), largely because exact names match books, adaptations, editions, namesakes, and other entities. This is a real automatic-coverage limitation. The picker makes those collisions usable without guessing.

Thirteen explicitly linked demonstrations then used actual live API statements, with developer-selected intended entities. They are **assisted demonstrations**, not the frozen automatic evaluation. Final-policy replay of the saved API statement data changed none of their outcomes: **5 supported, 2 contradicted, 6 insufficient**.

| Claim (intended entities explicitly selected) | Result | Exact evidence |
| --- | --- | --- |
| Pride and Prejudice written by Jane Austen | SUPPORTED | [Q170583 P50](https://www.wikidata.org/wiki/Q170583#q170583-B75E4AC3-63D2-446B-80A6-A9E358FEAC48), author Q36322; **import-only reference records, externally unreferenced** |
| Pride and Prejudice written by Charles Dickens | INSUFFICIENT | Different listed author is not a closed-world contradiction |
| Pride and Prejudice **not** written by Jane Austen | CONTRADICTED | Same exact positive P50 statement conflicts with explicit negation |
| Canberra capital of Australia | SUPPORTED | [Q408 P36](https://www.wikidata.org/wiki/Q408#q408-0A27874B-64AE-4798-A26A-1CC6011516BF), value Q3114; references attached |
| Canberra **not** capital of Australia | CONTRADICTED | Same exact current statement conflicts with explicit negation |
| Sydney capital of Australia | INSUFFICIENT | Q408 does not establish Q3130 for this relation; no state/country substitution |
| Sydney capital of New South Wales | SUPPORTED | [Q3224 P36](https://www.wikidata.org/wiki/Q3224#q3224-56A3E4C6-33C4-4215-9377-83030324561F); **unreferenced** |
| Pretoria a capital of South Africa | INSUFFICIENT | Qualified/multiple-capital context requires review |
| Rio de Janeiro capital of Brazil in 1950 | SUPPORTED | [Q155 P36](https://www.wikidata.org/wiki/Q155#Q155-21140730-4833-9970-92a7-e2db71649b10); historical interval applies; **unreferenced** |
| Eiffel Tower opened in 1889 | SUPPORTED | [Q243 P1619](https://www.wikidata.org/wiki/Q243#Q243-cde015cb-4ddf-19f9-8f24-d1576c7d3e6c); two actual opening statements agree at year precision; references attached |
| Eiffel Tower opened in 1989 | INSUFFICIENT | No matching official-opening statement; other years are not assumed exhaustive |
| Hamlet opened in 1600 | INSUFFICIENT | Required P1619 property absent |
| Rome capital of Vatican City | INSUFFICIENT | No applicable value established; no contradiction fabricated |

The Eiffel result reads official-opening statements, not an exposition/construction paragraph. The Sydney national/state distinction follows the exact territory QID. A negative claim can be contradicted by a matching positive statement; incorrect positive author/capital/date claims can still abstain because multiplicity and completeness are not assumed.

The linked live run made **23 Wikidata requests**, with **13 provider memory-cache hits**. Observed total latency p50/p90/p95 was **1326.91 / 2127.96 / 2154.24 ms**, mixing cold and warm requests. It made no Groq, Cloudflare, hosted Hugging Face, or local neural requests. Earlier unsuccessful/unlinked runs remain in separate raw files; their counts must not be conflated with this run. Attached references were not independently checked.

## Frozen 30-case evaluation: incomplete

`validation_cases.json` fixes 30 new diagnostic claims (seed 42 provenance), including five literary authors, country and state capitals, multiple/historical capitals, three opening-date subjects, incorrect values, negation, collisions, missing properties, unsupported statements, and hedging. **27/30 are syntactically eligible**; eligibility does not imply entity resolution or evidence availability. Eiffel/Sydney/Austen are demonstrations, not primary evaluation cases. Factual reference expectations are developer-authored and cite external sources; no independent annotation is claimed.

The final noninteractive run attempted `s01` and completed **0/30** comparable cases. Wikidata returned HTTP 200 with API error `maxlag` and `Retry-After: 5`; a direct diagnostic identified effective query-service lag **6.8 seconds** (reported query-service lag 408 seconds). The batch respected `maxlag=5`, saved progress, and stopped. Earlier initial smoke attempts are preserved separately. Interactive reads are permitted to omit maxlag under MediaWiki policy; no HTTP access restriction was bypassed.

Consequently the planned A (NLI), B (structured eligible subset), and C (combined) precision, recall, false support, false contradiction, abstention, entity-resolution-error, and mapping-error comparison is **not available**. No partial performance numbers are used as evidence of improvement. No statement that the zero-error/eight-resolution GO target was achieved is justified. Final `evaluation_final/summary.json` reports completed 0, target 30, metrics null. Successful cached work is not recomputed on resume; failed attempt rows are retained.

Final-run provider activity: 1 Wikidata request, 1 maxlag response, 2 Wikipedia response-cache hits, 2 embedding-text cache hits, and 1 Cloudflare embedding request. No Groq or hosted Hugging Face request occurred. Those are invocation counts, not reconstructed historical totals. The single NLI baseline case abstained; that is not a transfer/reliability conclusion.

Observed evaluation-process peak RSS was **460,406,784 bytes (~439 MiB)** with local ONNX, and current RSS 314,036,224 bytes. The structured service alone was observed around **66 MiB RSS** before browser validation. These are local measurements, not a cloud-hosting memory guarantee. Both are below the 1 GB local target.

## Safety, tests, and decision

The provider is read-only, fixed-host, serialized, cached, and opt-in. Production environment and remote clients cannot activate the route. Missing/unknown/deprecated/qualified/conflicting statements abstain. Statement references are exposed, including absence. Mismatched values never imply contradiction merely through omission. Pure provided-claim mode has no generation or neural call; disagreement between decisive methods yields experimental insufficient evidence.

The original NLI temporal-association/completion/national-capital expected failures remain visible. This feature does not repair the neural model or promote it. The structured unit tests cover parsing, explicit entity selection and label validation, ambiguity, property identity, legacy lowercase statement IDs, ranks, time intervals, precision, references, missing/unknown/no-value statements, multiple authors/capitals, provider cooldown, request reuse, resume/metric denominators, and development/loopback restrictions. The full verification record is reported with the delivery.

Final checks: **379 backend tests passed, 3 pre-existing NLI expected failures, 0 failures**; Ruff check, Ruff formatting (89 files), and pip check passed. **25 frontend tests passed**; lint and production build passed. Live Playwright verification exercised subject and author selection and returned exact P50 support with three claim-only HTTP 200 requests (request IDs in `verification.json`), using seven Wikidata reads and no generation/NLI call. Mocked browser checks verified claim reuse and hiding late results for edited inputs. A cached confirmation used no additional provider request. The screenshot is `docs/figures/structured_verification.png`.

Known sprint-wide provider accounting: **73 Wikidata read requests** (60 across the preserved demo runs, seven in the live browser flow, three batch attempts, three direct diagnostics). Four responses carried API `maxlag` (HTTP 200); no HTTP 429 occurred. The three batch attempts used a total of two live Wikipedia requests, four Wikipedia response-cache hits, three Cloudflare embedding requests, and four embedding-text cache hits. No Groq or Hugging Face inference was called. Requests from offline mocks and documentation browsing are not provider inference counts. Final structured-service RSS/peak were 69,550,080 / 69,615,616 bytes.

Files touched for this sprint: `backend/app/structured_verification.py`, experimental configuration/route/health additions in `config.py`, `main.py`, `schemas.py`, `.env.example`, the ignored local `.env`; `tests/test_structured_verification.py`; `scripts/run_structured_verification.py` and `run_structured_demos.py`; frontend API/types/App, the existing NLI card's reuse callback, the new structured card/reference-label helper and tests; this result directory, `docs/STRUCTURED_VERIFICATION_V1.md`, the dashboard screenshot, README link, and selected-artifact `.gitignore` entries. No new runtime dependency was added.

**Decision:** usable for further development as an assisted, narrow structured-evidence tool. **No automatic-verifier or production GO claim:** the locked evaluation remains incomplete, automatic name resolution is restrictive, and the suggested eight-case frozen-evaluation target was not met. Resume the unchanged batch after Wikidata lag recovers; do not tune on its results. No commit, push, or deployment was performed.
