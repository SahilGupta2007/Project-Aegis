# Experimental evidence retrieval validation

This experiment compares the unchanged Wikipedia/BGE baseline with a separately selected `candidate_v1` retrieval path. Production `WikipediaRetriever`, rule verification, PASS/BLOCK/REVIEW aggregation, frozen extraction, Model A, and ONNX weights are unchanged by this work. Local-NLI thresholds remain entailment 0.60, contradiction 0.98, and lexical relevance 0.30. The existing live qualifier/uncertainty guard is also held fixed.

## Diagnosis before implementation

The [baseline failure analysis](../backend/benchmark_results/retrieval_improvement/baseline_failure_analysis.md) records a fresh capture of all five original claims before the candidate was implemented. All five Wikipedia responses warned that `exchars=6000` exceeded 1,200 and that `exlimit=3` was lowered to one whole-article extract. Only one of the three returned pages had text, approximately 1,200 characters long. The [official TextExtracts documentation](https://www.mediawiki.org/wiki/Extension:TextExtracts#API) explains both constraints. The old code then kept just two sentences before BGE ranking. Saved historical traces retain scores but not historical search-hit ordering; the new capture does not pretend to reconstruct unrecorded history.

The Fleming discovery sentence lost its named subject; a contiguous preceding context window can recover it. The Mars extract already contained an explicit absence-of-crewed-missions sentence, which the lexical two-sentence pruning lost. Eiffel search also retrieved replicas and the engineer's biography. These are distinct from the model's observed high contradiction scores on future settlements and unrelated towers.

## Frozen protocol and reference limitations

[validation_cases.json](../backend/benchmark_results/retrieval_improvement/validation_cases.json) contains 36 fixed claims. Nine development cases include the five prior live questions; 27 held-out cases cover nine other subject families, with nine support, nine contradiction, and nine conservative-review expectations. Sources include NASA, the Nobel Foundation, the British Museum, the Science Museum, English Heritage, ESO, the Australian National Capital Authority, Smithsonian, the African Union, Folger, the National Archives, and the Eiffel Tower operator. Source URLs and the factual basis are recorded per family.

The labels are **assistant-authored source-grounded reference expectations**, not independent human annotations. No Groq/NLI predictions constructed them. The uncertain/neutral/compound cases express review expectations for propositions unestablished by the cited reference; their label does not assert universal unknowability or a proved false fact. The paired cases are clustered around 14 subjects and are not independent random samples. They support descriptive findings only. Development outputs were inspected, but the candidate remained unchanged for the held-out evaluation; no repeated threshold or heuristic tuning used those held-out cases.

`protocol.json` freezes case contents, provider model/pooling, model revision, thresholds, code hashes, and a three-passage NLI budget. Both strategies have the same maximum of four Wikipedia requests per claim. The baseline normally uses two; the candidate can use two searches plus two individually extracted pages. Candidate embeddings are batched, at most 25 distinct texts for one claim; the same Cloudflare BGE model and mean pooling apply. Numeric mismatches do not reject passages: the correct date/quantity is needed to contradict an incorrect claim.

## Candidate implementation

The opt-in retriever corrects full-extract API parameters, preserves search order as a tie-breaker, and adds one deterministic primary-entity query. It prioritizes exact subject titles, checks redirects/disambiguation metadata, and reads at most two pages. It processes complete sentences within a 60,000-character article bound, keeps section and revision identifiers, and retains exact contiguous source offsets. Long sentences are omitted rather than cut into apparently complete evidence. Pronoun-led sentences can include up to three preceding adjacent sentences from the same section. A bounded pool of at most 24 candidates reaches BGE.

Selection uses interpretable subject/relation eligibility, relation coverage, then embedding similarity. It records rejection reasons, preserves dates/negation in the source, and rejects incomplete lexical coverage of compound relations. Embeddings still measure relevance, not truth. No NLI scores choose the evidence. The unchanged NLI policy can abstain on competing support/contradiction, and the unchanged live qualifier guard can conservatively over-abstain. Surface-level entity matching can still confuse replicas or incidental mentions; expanded retrieval can expose more misleading text. These are measured limitations, not claims of semantic resolution.

## Reproduction and dashboard

Install the already documented optional local-NLI dependencies and pinned model. Keep credentials in ignored `backend/.env`. Use `BACKEND_ENV=development`, `AEGIS_LOCAL_NLI_ENABLED=true`, `AEGIS_EMBEDDING_PROVIDER=cloudflare`, and `CLOUDFLARE_EMBEDDING_POOLING=mean`. `AEGIS_EXPERIMENTAL_RETRIEVAL_STRATEGY=baseline` preserves the default. `candidate_v1` is available explicitly for local diagnostics.

The loopback-only endpoint is `POST /api/experimental/inspect-local-nli`, with e.g. `{"prompt":"Who discovered penicillin and when?","retrieval_strategy":"candidate_v1"}`. The Vite development card has a strategy selector, queries, candidate counts, eligibility/rejection reasons, selected sources, scores, and experimental result. Its status has no production authority; the ordinary inspection button continues to use production verification.

From `backend`, use the project-local interpreter:

```powershell
.venv/Scripts/python -m scripts.diagnose_evidence_retrieval
.venv/Scripts/python -m scripts.run_retrieval_validation --split development
.venv/Scripts/python -m scripts.run_retrieval_validation --split held_out
.venv/Scripts/python -m scripts.run_retrieval_validation --report-only
.venv/Scripts/python -m scripts.run_retrieval_validation --smoke
```

Completed `(case_id, strategy)` pairs resume without recomputation. Protocol mismatch stops rather than overwrites. Public Wikipedia responses, normalized embeddings keyed by model/pooling/text, and ONNX pairs keyed by revision/input length/premise/hypothesis are cached in ignored `backend/.benchmark_data/retrieval_improvement.sqlite`. Provider accounting records only sanitized metadata. Quota/provider errors preserve completed rows and stop; no paid fallback or HF inference exists in this runner. Raw public article snapshots and detailed traces remain ignored.

## Metrics

Verification metrics compare experimental labels with the frozen reference expectations. They are not production guardrail accuracy. False contradiction is predicted CONTRADICTED among non-CONTRADICTED references; false support is predicted SUPPORTED among non-SUPPORTED references. Abstention is INSUFFICIENT_EVIDENCE output. Incorrect PASS/BLOCK-equivalent counts are diagnostic names only; this path emits no production PASS/BLOCK.

Retrieval annotations are limited. Exact semantic evidence precision@3 and exhaustive evidence recall@3 are **not estimable without per-passage review** and remain null. Instead, the report provides transparent frozen title/regex proxies: reference-article search hits, topic overlap, and decisive-reference-signature hits in candidates and selected passages. Those signatures can match incidental text or miss paraphrases; they are not semantic adjudication. A same-baseline-pool ranking replay separates selection effects from expanded retrieval without extra provider calls. Failure stages inferred from these signatures are explicitly proxies. Full selected passages, URLs, scores, and reference labels are available for review in the generated case report.

Final numerical comparisons, provider accounting, latency/memory, error observations, and the GO/NO-GO recommendation are recorded in the adjacent [experiment report](../backend/benchmark_results/retrieval_improvement/final_report.md).

## Completed comparison

All 36 cases completed under both strategies: 72 fixed-claim records. A further five Groq-generated-answer inspections exercised the candidate. No frozen model, NLI threshold, extraction behavior, production retrieval code, or production verdict behavior changed. The cases are specified explicitly; the recorded seed 42 is metadata, not evidence of random sampling.

The primary held-out comparison is:

| Metric | Baseline | Candidate |
| --- | ---: | ---: |
| Reference article found in search | 19/27 | 27/27 |
| Selected reference-signature hit among decisive references | 7/18 (38.9%) | 13/18 (72.2%) |
| Reference-article precision proxy among selected passages | 64.2% | 91.4% |
| Support recall | 55.6% (5/9) | 44.4% (4/9) |
| Contradiction recall | 22.2% (2/9) | 22.2% (2/9) |
| Contradiction precision | 66.7% (2/3) | 100% (2/2) |
| False contradiction | 5.6% (1/18) | 0/18 |
| False support | 5.6% (1/18) | 0/18 |
| Insufficient-evidence output | 66.7% (18/27) | 77.8% (21/27) |
| Incorrect support / contradiction decisions | 1 / 1 | 0 / 0 |

Across all 36, support recall fell from 50.0% to 35.7%, contradiction recall from 27.3% to 18.2%, and abstention increased from 66.7% to 80.6%. Signature hits increased from 9/25 to 18/25 decisive-reference cases. Same-pool ranking replay retained only 7/25, so source expansion/context—not re-ranking the original two sentences—accounts for the coverage proxy gain. None of these title/signature measures is semantic evidence precision or exhaustive recall; those remain unmeasured.

The candidate's zero observed false decisive outputs must be interpreted cautiously. The baseline false Rosetta contradiction arose from an ancient inscription date rather than a discovery date. The candidate retrieved the discovery sentence (entailment 0.997), but an incidental “after” elsewhere caused review. Sydney still receives raw entailment 0.865 on a New South Wales state-capital sentence; the candidate's review came from a different passage containing “would,” not a corrected national/state distinction. A passage about two branchial hearts gets contradiction 0.994 against three hearts in total, conflicting with valid entailment evidence. These are model/qualifier-scope failures after retrieval, not missing-source failures. The qualifier guard was held fixed.

Fleming's recovered contiguous source context scores entailment 0.993. Eiffel remains problematic: replicas and Blackpool-related passages can satisfy surface entity/relation checks despite referring to another tower. Ada's birth date can lose to incidental birth mentions. Partial compound, unestablished, and hedged reference cases all abstained in this set, without proving general safety. Embedding score distributions overlap: candidate wrong-reference-page text has median relevance about 0.615 versus 0.734 for supported-reference-signature text. Topic similarity does not establish the asserted relation.

The five original questions, using fresh Groq answers and candidate retrieval, produced:

| Question | Answer / extraction | Experimental outcome |
| --- | --- | --- |
| Eiffel opening | `1889`; contextual | INSUFFICIENT_EVIDENCE, qualifier guard with misleading other-tower passages |
| Penicillin | Fleming discovered penicillin in 1928; standard | SUPPORTED, named contiguous discovery context |
| Human on Mars | No human landing; robotic missions; future plan; standard, three claims | All INSUFFICIENT_EVIDENCE, extraction uncertainty overrides |
| WWII end | `1945`; contextual | INSUFFICIENT_EVIDENCE; valid end-year evidence accompanied by “after” text |
| Pride and Prejudice | `Jane Austen`; contextual | INSUFFICIENT_EVIDENCE; valid author evidence accompanied by before/until text |

Detailed search results, selected evidence, source URLs, all scores, and per-case expectation matches are in [case_results.md](../backend/benchmark_results/retrieval_improvement/case_results.md). The raw generated-answer traces are preserved locally in ignored `live_questions.json`. No result is labeled correct merely because it agrees with Groq.

## Provider cost, performance, and security

The instrumented comparison/smoke made 118 Wikipedia, 70 Cloudflare embedding, and 10 Groq requests, plus ten earlier Wikipedia diagnosis requests: **128 Wikipedia total**. There were zero HF inference requests and zero provider/rate/quota errors. Cache hits: 126 Wikipedia responses, 405 embedding texts, and 21 NLI pairs; 165 NLI pairs were actually inferred locally. A resume check skipped all completed rows and made zero requests. These are observed request counts, not a monetary bill or unlimited-free guarantee.

Across the fixed claims, measured baseline versus candidate p50/p95 totals were 1.239/1.871 seconds versus 1.404/3.141 seconds. Cloudflare p50 was 173 versus 254 ms, summed ONNX inference p50 47 versus 86 ms. These measurements mix cache hits and cold calls; baseline ran first. Cold request budgets are two Wikipedia calls versus up to four, while shared public pages lower measured counts. The candidate processes more evidence and has a clear tail-latency cost. CPU session loads observed in the fixed comparison were 1.53 and 2.05 seconds. Peak RSS was **442.5 MiB**, with Model A shadow configured off; memory was measured per process, not separately attributable to each strategy. This meets the local 1 GB target here, without establishing fit on a 512 MiB host. ONNX concurrency remains one and CPU threads two. CPU utilization was not separately instrumented.

The configured current credentials were scanned against 110 source/report/cache files with zero matches. `backend/.env`, raw predictions/provider events, article caches, and model weights remain ignored; no real `.env` is tracked. All-ref committed diffs contained no Cloudflare token-pattern match, and `.env.example` history contained no credential-like value. The previously exposed sample's validity/revocation was not tested externally; if it was a live token and has not already been revoked, it still requires revocation. Logs contain public fixed claims, source text, and sanitized diagnostics; no authorization header or account credential is cached. Nothing was committed, pushed, or deployed.

## Recommendation

**GO for keeping the explicit development candidate available for further comparison; NO-GO for making it default or production-authoritative.** Keep the baseline default. Better source coverage is demonstrated by transparent proxies and concrete Fleming context, but supported-claim coverage worsens and the zero-error result partly depends on broad, incidental abstention. The next step is review of selected-passage attribution and qualifier scope under a separately frozen protocol, not model training or threshold changes.

This pass adds `app/experimental_retrieval.py`, benchmark/cache/metric tooling, diagnosis/evaluation/report scripts, regression tests, the new results directory, and this document. It updates only the experimental live pipeline/config/request wiring, development UI/API types, `.env.example`, README, and artifact ignore rules. The normal production inspection algorithm and provider-call path are unchanged.

## Verification and files

Final project-local backend checks: **344 tests passed** with one Starlette/anyio deprecation warning; Ruff check passed; Ruff format check passed (80 files); `pip check` passed. Frontend lint, **19 tests** across four files, and production build passed. The production frontend build output remains unchanged because the diagnostic card is gated to Vite development. Browser visual inspection and CPU utilization measurement were not performed.

Implementation/configuration files touched in this pass: `backend/app/experimental_retrieval.py`, `backend/app/local_nli_live.py`, `backend/app/config.py`, `backend/app/main.py`, `backend/.env.example`; `frontend/src/api.ts`, `frontend/src/types.ts`, `frontend/src/components/ExperimentalLocalNLI.tsx`; `.gitignore`, README. Research tooling: `backend/benchmarks/retrieval_validation.py`, `backend/scripts/diagnose_evidence_retrieval.py`, `backend/scripts/run_retrieval_validation.py`, `backend/scripts/report_retrieval_validation.py`, `backend/tests/test_experimental_retrieval.py`. Documentation/results: this file and the new `backend/benchmark_results/retrieval_improvement/` summaries, protocol, fixed cases, baseline analysis, case report, provider/error/security/verification records. Other pre-existing worktree changes were preserved. No commit, push, or deployment occurred.
