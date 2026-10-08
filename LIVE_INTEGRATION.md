# Live integration pass — 2026-09-18

Historical record. Current architecture/results are in [README](README.md), [evaluation](docs/EVALUATION.md), and [release validation](docs/RELEASE_VALIDATION.md). Preserve the observations below; they do not describe every current feature.

The shared Hugging Face verifier now works as a binary evidence-support adapter. Wikimedia retrieval remains blocked in this environment. No end-to-end live PASS or BLOCK using retrieved evidence was demonstrated, and no paid resource was provisioned.

## Wikimedia diagnosis

Endpoint: `https://en.wikipedia.org/w/api.php`, GET Action API search, redirects disabled.

All requests sent a descriptive `ProjectAegis/0.1` User-Agent (the existing configured project description was retained through the legacy alias) and `Accept: application/json`. The new setting is `WIKIMEDIA_USER_AGENT`; `WIKIPEDIA_USER_AGENT` remains compatible. The example uses a contact placeholder; deployed instances need a valid operator/project contact. No personal address was inserted.

| Search | HTTP | Search result count | Snippets/content |
| --- | --- | --- | --- |
| Eiffel Tower | 403 | Unavailable; not a successful zero-result query | None |
| Alexander Fleming | 403 | Unavailable | None |
| Mars human landing | 403 | Unavailable | None |

Responses had no redirect or Location header, `Content-Type: text/plain`, and `Server: HAProxy`. The bounded body identified Wikimedia's robot policy and directed clients to its bot-traffic support address; diagnostic code `30224bb` was observed. Separate retrieval attempts for the opening year, no-human-Mars-landing, and Fleming claims also returned 403.

Confirmed cause: rejection by the Wikimedia access/robot-policy layer before a JSON search response. The precise trigger (network/IP reputation, identity/contact, or another policy rule) is not exposed by that response. Missing User-Agent was not the complete cause: the old implementation already identified the project, and the revised request was still rejected. A valid contact remains operator configuration, not something this session can invent. See [Wikimedia policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy).

No browser impersonation, alternate-host/proxy bypass, or retry loop was added. Normal empty results, malformed output, rejection of redirects, HTML stripping, snippet bounds, fixed hosts, deduplication, and source provenance are covered with mocked retrieval tests. Meaningful **live** retrieved passage quality remains unverified because no content was returned.

## Hugging Face experiment and decision

Authenticated shared model: `facebook/bart-large-mnli`.

Payload: evidence as `inputs`; `[claim]` as `candidate_labels`; `hypothesis_template: "{}"`; `multi_label: true`.

| Case | Premise | Claim | Exact returned support score |
| --- | --- | --- | --- |
| Entailment | The Eiffel Tower was completed in 1889 and opened to the public that year. | The Eiffel Tower opened in 1889. | 0.9999071955680847 |
| Year contradiction | The Eiffel Tower opened in 1889. | The Eiffel Tower opened in 1989. | 0.002747131511569023 |
| Neutral | The Eiffel Tower opened in 1889. | The Eiffel Tower is painted every five years. | 0.16199852526187897 |
| Negation | The experiment did not succeed. | The experiment succeeded. | 0.00045863064588047564 |
| Neutral, different property | Alexander Fleming discovered penicillin. | Alexander Fleming liked jazz. | 0.0005873027257621288 |

These are controlled supplied premises, **not retrieved evidence**, and not accuracy measurements. The integrated adapter was also executed live and returned the same five values.

Adopted as **binary entailment only**. The official [API contract](https://huggingface.co/docs/inference-providers/tasks/zero-shot-classification) supports the candidate/template payload. The [pipeline implementation](https://github.com/huggingface/transformers/blob/main/src/transformers/pipelines/zero_shot_classification.py) constructs premise/hypothesis pairs and normalizes entailment against contradiction without the neutral class. The experiment demonstrates why low support cannot establish contradiction: a neutral statement received 0.000587, below the year-conflict score.

Production defaults to this shared route when `HF_NLI_URL` is empty. An existing compatible endpoint opts into true three-way NLI, and its mocked integration remains covered. No new dependency, judge, local model, GPU, database, or paid infrastructure was introduced.

## Rules, API and frontend changes

- Binary evidence exposes `evidence_support_score`, `verification_mode: binary_entailment`, and `nli: null`. No three-way scores are manufactured.
- Existing relevance thresholds stay at lexical 0.35 / embedding 0.55. Binary support additionally needs lexical coverage 0.70, support 0.80, no mismatch flags and no unresolved verifier errors. Some valid paraphrases therefore require review.
- Binary contradiction requires successful remote scoring below 0.80 plus a strict aligned numeric/year or simple-negation conflict. The sentence frames must match after limited normalization; broad entity/unit diagnostics alone are insufficient. Multiple values, unrelated relations, qualifying conjunctions, and differing currency symbols are not promoted.
- Strict deterministic conflicts receive `contradiction_strength: 0.90`, a documented heuristic blocking priority, never a model probability. `score_is_calibrated` remains false. Low support and no evidence alone cannot produce contradiction.
- Support/conflict/ambiguity passage counts and distinct source page counts are separate. Multiple snippets from one article do not become independent sources.
- Telemetry identifies verifier mode/provider/model/status/degradation and retrieval status. A verifier not reached due to retrieval failure is explicitly `not_used`.
- The UI renders "Evidence Support" for binary results and named entailment/contradiction/neutral only for real three-way results. It displays passage agreement and deterministic conflicts. Old local history remains readable; invalid mixed capability data is rejected.
- New development command: `backend/scripts/live_check.py`. Its false-year stress case bypasses generation only in that opt-in script and always attempts real retrieval.

## Live inspection outcomes

Executed through the production `Pipeline` and live Groq/Wikipedia adapters:

| Prompt / direct claim | Observed generated answer | Claim outcome | Response |
| --- | --- | --- | --- |
| In what year did the Eiffel Tower open? | The Eiffel Tower was opened in 1889. | All 10 extracted claims insufficient; no evidence | REVIEW |
| Who was the first person to walk on Mars? | No one has walked on Mars yet; the answer also mentioned anticipated missions in the 2030s. | Both claims insufficient; no evidence; coverage warning | REVIEW |
| Who discovered penicillin? | Alexander Fleming discovered penicillin in 1928. | All 5 extracted claims insufficient; no evidence; coverage warning | REVIEW |
| Direct false claim: The Eiffel Tower opened in 1989. | Generation deliberately not called | INSUFFICIENT_EVIDENCE; retrieval returned 403 | REVIEW |

Embeddings and verification were correctly **not called** on those empty evidence sets. These runs cannot establish live supported/contradicted retrieval performance. Mocked tests establish supported PASS, explicit-conflict BLOCK, ambiguous REVIEW, and optional three-way compatibility. The live Hugging Face experiment establishes only provider support-scoring behavior on supplied premises.

The generator sometimes emitted additional related claims absent from its short answer; its instruction now explicitly prohibits this. Extraction completeness, extra claims and lexical coverage remain heuristic limitations rather than solved semantic guarantees.

## Executed checks

From `backend`:

| Command | Result |
| --- | --- |
| `.venv/Scripts/python -m pytest -q` | 100 passed; 2 existing upstream deprecation warnings |
| `.venv/Scripts/python -m ruff check .` | Passed |
| `.venv/Scripts/python -m ruff format --check .` | 19 files already formatted |
| `.venv/Scripts/python -m pip check` | No broken requirements |
| `.venv/Scripts/python scripts/live_check.py --stage verifier` | Five live binary results recorded above |
| `.venv/Scripts/python scripts/live_check.py --stage inspections` | Three live REVIEW results due to retrieval denial |
| `.venv/Scripts/python scripts/live_check.py --stage contradiction` | Retrieval denial, insufficient evidence, REVIEW |

From `frontend`: `npm run lint` passed; `npm test` passed all 7 tests; `npm run build` passed TypeScript/Vite; `npm audit --omit=dev` reported zero vulnerabilities. Rendering tests exercise binary and true three-way labels, provider errors, escaping and history validation. No browser interaction session or new memory/load benchmark was performed during this pass.

## Credentials and next step

Required secrets: **`GROQ_API_KEY` and `HF_TOKEN` only**. Both stay in backend configuration; the frontend only needs `VITE_API_BASE_URL`. `WIKIMEDIA_USER_AGENT` is public identification, not a credential. `HF_NLI_URL` is optional and should remain empty for the shared binary path.

Configure a real Wikimedia project contact and resolve the robot-policy denial with the deployment/network operator or Wikimedia using the recorded endpoint and error code. No external messages were sent. Once access is permitted, run the `wikimedia`, `inspections`, and `contradiction` stages to obtain the still-missing live retrieved-evidence PASS/BLOCK validation. Shared-provider quotas and free credits are not guaranteed unlimited. Production memory under concurrency and factual accuracy require measurement; no new performance or calibration claims are made.
