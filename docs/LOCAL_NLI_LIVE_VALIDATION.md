# Development-only live local-NLI validation

## Scope and setup

This path reuses Aegis's frozen Groq generation/hybrid extraction, Wikipedia Action API retriever, Cloudflare BGE ranking, pinned CPU ONNX NLI session, and experimental SciFact-selected policy. The policy thresholds remain **entailment 0.60, contradiction 0.98, lexical relevance 0.30**. Evidence is the NLI premise; the claim is the hypothesis. Scores are **uncalibrated**. A separate conservative live-source gate abstains on obvious hedged, conditional, planned, or proposed language. It never feeds the production rule verifier or issues an HF BART request.

The retriever keeps up to six distinct passages per claim. The experimental path embeds distinct claim/passage texts together with Cloudflare, reorders passages by embedding relevance, and sends up to the configured three passages per claim through the shared ONNX session. Frozen aggregation applies its own lexical relevance check and abstains on decisive support/contradiction conflict. A failed embedding call does **not** fall back to lexical-only NLI. The qualifier gate is intentionally coarse and can over-abstain; it is not a semantic uncertainty detector.

The path is disabled unless `BACKEND_ENV=development` and `AEGIS_LOCAL_NLI_ENABLED=true`. It also requires `AEGIS_EMBEDDING_PROVIDER=cloudflare`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `GROQ_API_KEY`, a legitimate `WIKIMEDIA_USER_AGENT`, and the pinned model under the configured `AEGIS_LOCAL_NLI_MODEL_PATH` (or the default ignored `.local_models` path). `AEGIS_LOCAL_NLI_MAX_LENGTH=256`, `AEGIS_LOCAL_NLI_MAX_CONCURRENCY=1`, `AEGIS_LOCAL_NLI_CPU_THREADS=2`, and `AEGIS_LOCAL_NLI_TIMEOUT_SECONDS=20` remain resource limits. Use the ignored `backend/.env`; never put credentials in a tracked file. Install `backend/requirements-local-nli.txt` and explicitly download the model as described in [LOCAL_NLI_EXPERIMENT.md](LOCAL_NLI_EXPERIMENT.md).

Run the backend bound to `127.0.0.1`, not `0.0.0.0`. The local-only `POST /api/experimental/inspect-local-nli` accepts `{"prompt":"Who wrote Pride and Prejudice?"}`. It returns generated answer, extracted claims and provenance, Wikipedia URLs/snippets, embedding status, three NLI scores, experimental statuses/reasons, provider failures, and phase latencies. The route returns 404 if disabled, in production, or requested from a non-loopback client/host. It does **not** return a production PASS/BLOCK/REVIEW verdict. Normal `POST /api/guardrail/inspect` remains unchanged and can still be REVIEW when HF BART is unavailable. This route is unauthenticated and must not be reverse-proxied to the public Internet.

In the Vite development dashboard, set `VITE_API_BASE_URL=http://127.0.0.1:8000` in an ignored local frontend environment file if needed, enter a prompt, and use **Run experimental inspection** in the separate developer card. The card says “Experimental local verification — not the production guardrail decision.” It is absent from the production frontend build. The existing inspection button still uses the production route. The reproducible terminal runner is `python -m scripts.run_local_nli_live`, with the experimental flag explicitly enabled locally. It writes raw traces to the gitignored `backend/benchmark_results/local_nli_experiment/live_validation.json`; `--question 3 --question 4` writes a separate recheck artifact.

## Observed live results

The first fixed run completed all five generated-answer cases and four prewritten-claim cases. A subsequent two-question recheck followed a narrowly scoped integration bug fix: “May 1945” no longer counts as modal *may*, and proposed/future evidence now triggers REVIEW-compatible abstention. The model and frozen thresholds did not change. Groq generated different Mars wording on recheck, so these are observations, not a controlled accuracy estimate.

| Case | Generated answer / tested claim | Retrieved Wikipedia evidence (excerpt) | NLI E / C / N on the most relevant shown passage | Final experimental status | Total latency |
| --- | --- | --- | --- | --- | --- |
| Eiffel | `1889` → “The Eiffel Tower opened in 1889.” | [Eiffel Tower](https://en.wikipedia.org/wiki/Eiffel_Tower): built from 1887 to 1889, but no explicit opening statement in the selected snippet | 0.522 / 0.038 / 0.441 | INSUFFICIENT_EVIDENCE; entailment below frozen 0.60 | 6.98 s |
| Fleming | “Alexander Fleming discovered penicillin in 1928.” | [Alexander Fleming](https://en.wikipedia.org/wiki/Alexander_Fleming): his 1928 discovery of benzylpenicillin; subject depends on the page title | 0.082 / 0.005 / 0.913 | INSUFFICIENT_EVIDENCE; no decisive standalone passage | 2.74 s |
| Mars (recheck), claim 1 | “No, no human has walked on Mars; no manned mission … has yet taken place.” → “no human has walked on Mars” | [Colonization of Mars](https://en.wikipedia.org/wiki/Colonization_of_Mars): *proposed* human settlement | 0.001 / 0.994 / 0.005 | INSUFFICIENT_EVIDENCE; proposed/future-source abstention | 6.71 s for both claims |
| Mars (recheck), claim 2 | “no manned mission to the Red Planet has yet taken place” | Unrelated [Venus](https://en.wikipedia.org/wiki/Venus) text | 0.004 / 0.756 / 0.240 | INSUFFICIENT_EVIDENCE; no decisive usable evidence | included above |
| WWII (recheck) | `1945` → “World War II ended in 1945.” | [World War II](https://en.wikipedia.org/wiki/World_War_II): date range ending 2 September 1945 | 0.858 / 0.021 / 0.121 | SUPPORTED experimentally | 3.03 s |
| Austen | `Jane Austen` → “Jane Austen wrote Pride and Prejudice.” | [Pride and Prejudice](https://en.wikipedia.org/wiki/Pride_and_Prejudice): novel by Jane Austen | 0.996 / 0.000 / 0.004 | SUPPORTED experimentally | 3.27 s |

The four prewritten claims bypassed Groq and extraction but used independent live Wikipedia retrieval, the same Cloudflare ranking, ONNX inference, and frozen aggregation. All four had healthy Cloudflare status and no provider failures.

| Prewritten claim | Top retrieved source | Top-passage E / C / N | Experimental result / reason | Total latency |
| --- | --- | --- | --- | --- |
| True: “The Eiffel Tower opened in 1889.” | [Eiffel Tower](https://en.wikipedia.org/wiki/Eiffel_Tower), construction ending 1889 | 0.522 / 0.038 / 0.441 | INSUFFICIENT_EVIDENCE / no decisive usable evidence | 1.62 s |
| False: “The Eiffel Tower opened in 1989.” | [Eiffel Tower](https://en.wikipedia.org/wiki/Eiffel_Tower), unrelated 2015 visitor count | 0.001 / 0.011 / 0.989 | INSUFFICIENT_EVIDENCE / no decisive usable evidence | 1.44 s |
| Neutral: “The Eiffel Tower contains a secret aquarium.” | Unrelated [CN Tower](https://en.wikipedia.org/wiki/CN_Tower) article | 0.000 / 0.998 / 0.002 | INSUFFICIENT_EVIDENCE / lexical relevance rejected high raw contradiction | 1.56 s |
| Hedged: “The Eiffel Tower may have opened in 1889.” | [Eiffel Tower](https://en.wikipedia.org/wiki/Eiffel_Tower), construction ending 1889 | 0.033 / 0.011 / 0.956 | INSUFFICIENT_EVIDENCE / no decisive usable evidence | 1.61 s |

These examples were fixed before live inspection and did not tune policy thresholds. The complete selected snippets and every evidence score, not just the displayed top passage, remain in the local ignored JSON traces.

The original Mars run had a dangerous false experimental contradiction: proposed settlements scored about 0.993 contradiction against “No human has ever walked on Mars.” The added live-source gate caught this *in the recheck*, but it is a lexical precaution, not semantic proof; an unqualified but misleading passage could still produce the same problem. The original WWII run incorrectly abstained because `May 1945` matched the word “may”; the recheck produced support after the parser correction. Ordinary negation, conflicting passages, missing evidence, ONNX failure, and overlength input have mocked safety tests, but this tiny live set does not establish general performance.

## Usage, latency, memory, and safety

The initial nine-case run made **10 Groq**, **20 Wikipedia**, **9 Cloudflare embedding**, **0 HF BART**, and **0 hosted HF inference** requests. The two-case recheck added **4 Groq**, **6 Wikipedia**, and **2 Cloudflare** requests. No provider errors, 429s, or quota failures occurred. These are request counts, not monetary cost or a guarantee of future free-tier availability.

One additional local FastAPI HTTP smoke (`Who wrote Pride and Prejudice?`) returned **HTTP 200**, “Jane Austen,” one experimental SUPPORTED claim, a Pride and Prejudice Wikipedia source URL, healthy Cloudflare status, and no provider failures. It took **5.89 s** (including a **1.56 s** ONNX cold load), with **445 MiB** peak service-process RSS. This probe was not included in the instrumented runner request counts above.

Initial-run measured total latency was **2.74–6.98 s** for generated-answer inspections and **1.44–1.62 s** for prewritten claims. Wikipedia retrieval took roughly **1.02–2.26 s** per case, Cloudflare embeddings **0.12–0.42 s**, and summed local ONNX inference **0.03–0.08 s** per case. The first lazy ONNX load took **1.84 s**; warm requests reuse the session. Tokenization was **0.4–3.4 ms** summed per case. These are in-process end-to-end timings, not HTTP browser timing. Peak process RSS was **436 MiB** in the recheck (initial **435 MiB**), below the local 1 GB target but not proof of fit on a 512 MiB host. CPU utilization was not instrumented. No GPU or hosted NLI was used.

Backend: `327 passed` (one Starlette deprecation warning), Ruff, format check, and `pip check` passed. Frontend: lint, `19 passed`, build passed. This records the verification state at the time of the experiment.

**Recommendation: NO-GO for production authority.** Genuine Wikipedia retrieval plus free local NLI works, but Eiffel/Fleming support is missed, the false Eiffel date is not caught, and proposed Mars evidence caused a high-scoring false contradiction before the explicit live gate. Keep the path local/development-only. A separately validated policy would need stronger evidence selection, uncertainty testing, and held-out live-noise evaluation before any PASS/BLOCK authority is considered.
