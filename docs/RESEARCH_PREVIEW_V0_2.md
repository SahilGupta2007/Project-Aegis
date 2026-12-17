# Project Aegis v0.2 research preview delivery

Validated locally on 18 November 2026. This is a reproducible research presentation, **not a production-reliability release**. No external inference, retrieval, Wikidata benchmark retry, training, threshold change or deployment was performed in this sprint.

## Inventory and delivered scope

| Deliverable | Existing work reused | v0.2 change |
| --- | --- | --- |
| Dashboard | Dark React workspace, production inspector/history, local-NLI and Wikidata developer cards | Explicit live/saved mode switch; shared statement display; reason taxonomy |
| Demonstration | Thirteen saved real API fixtures and frozen structured policy | Browser demonstration works without backend or credentials, including a production frontend build |
| EDA | Existing executed SciFact/FEVER/FEVERFact notebook, optional EDA environment | Axes/provenance/quality checks improved; re-executed all cells using the project EDA kernel |
| Annotation | Existing frozen cases and saved evidence | New 25-row independent evidence-quality worksheet; every reviewer field blank |
| Research documentation | Frozen reports, model metadata, source/license and setup documents | Coherent research README, updated notebook instructions and this validation record |
| Safety | Existing isolated experimental routes and authoritative production rules | Backend serving code unchanged; offline unit/browser checks confirm presentation separation |

All existing backend application files and historical benchmark/result files were hashed before work. Final verification compares the same files; see `research_preview_validation.json`. The structured sample remains 0/30 due to the previously observed maxlag. Assisted benchmark evaluation remains unmeasured: there are no user-selected QIDs for those cases, and none were invented or borrowed from demonstrations.

## Demonstration instructions

From the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

Open **http://127.0.0.1:5173/?demo=structured**. Alternatively choose **SAVED RESEARCH DEMONSTRATION**. No backend is required. The saved mode suppresses the health request and exposes no live inspection action. Select an example and expand its statement and reference records.

For a static-build presentation: `npm run build`, then `npm run preview`; use the printed local URL with `?demo=structured`. A static demonstration is safe to display without enabling any experimental backend route. Nothing is deployed by these commands.

Suggested presentation sequence:

1. Austen authorship: exact work Q170583, P50, author Q36322. Disclose import-only references.
2. Negated Austen authorship: the same applicable positive statement contradicts explicit negation.
3. Canberra/Australia: exact country Q408 P36 value Q3114.
4. Sydney/Australia versus Sydney/New South Wales: country relation insufficient; state relation matches Q3224 P36 Q3130. No state/national substitution.
5. Eiffel Tower: Q243 P1619 matches year 1889. Stored dates differ on day (March 31 versus May 15), so no unique official-opening day is claimed.
6. Hamlet opening: missing P1619 abstains; publication/inception is never substituted.

All thirteen original saved statuses are retained: 5 support, 2 contradiction, 6 insufficient. These are demonstration counts, **not accuracy**. Entity choices were developer-assisted, not automatic or independently human validated. Historical retrieval timestamps are explicitly missing. The displayed replay latency is not fresh API latency. The source capture and frozen policy hashes, original request IDs, statement values, qualifiers, URLs and reference records remain available. References are exposed, not independently checked.

There is no automatic fixture fallback when a live provider fails. Live workspace and saved mode are visually and semantically separate. The production threshold slider retains its original meaning.

## Explainable dashboard taxonomy

These categories are presentation mappings of explicit existing metadata. No backend decision algorithm, score or threshold changed.

| Category | Recorded basis |
| --- | --- |
| `EVIDENCE_NOT_FOUND` | NLI `no_evidence` |
| `ENTITY_AMBIGUOUS` | Backend explicitly says subject/object unresolved or ambiguous; text preserves both possibilities |
| `RELATION_UNSUPPORTED` | `STRUCTURED_UNSUPPORTED_RELATION` |
| `STATEMENT_MISSING` | Exact backend reason says applicable property/value was not established; no closed-world falsity claim |
| `EVIDENCE_NOT_DECISIVE` | No decisive usable evidence, rejected passages, uncertainty safeguard, or backend's combined unknown/qualified/conflicting-statement reason |
| `EVIDENCE_CONFLICT` | NLI policy explicitly reports competing support/contradiction signals |
| `PROVIDER_UNAVAILABLE` | Structured provider error or explicitly unavailable embeddings |
| `INPUT_UNSUPPORTED` | Recorded extraction, hedge or past-without-year uncertainty |
| `VERIFICATION_INCOMPLETE` | NLI explicitly records incomplete inference; individual errors remain visible |
| `STRUCTURED_STATEMENT_MATCH` | Exact applicable property/value match reason |
| `EXPLICIT_STATEMENT_CONFLICT` | An applicable positive statement contradicts the claim's explicit negation |
| `EXPLICIT_NO_VALUE` | An actual applicable no-value statement, not mere omission |
| `EXPERIMENTAL_ENTAILMENT` / `EXPERIMENTAL_CONTRADICTION` | Existing local-NLI policy decision codes; explicitly uncalibrated and non-authoritative |
| `REASON_UNAVAILABLE` | Unknown/missing reason; no explanation inferred from scores |

Structured support is labelled **EXPERIMENTAL SUPPORT FROM STRUCTURED DATA**. Provider errors, unsupported relations, insufficient statements and explicit contradictions have separate labels. Recorded raw reasons remain expandable. The standard production display retains original rule reasons and identifies its authority.

## Executed EDA

[Project_Aegis_EDA.ipynb](../notebooks/Project_Aegis_EDA.ipynb) contains **36 cells, 16 executed code cells and 13 embedded PNG figures**, approximately 0.74 MB. Execution counts run 1–16 with zero cell errors; notebook schema validation passed. Representative class-distribution, correlation and extraction-complexity plots were visually inspected for rendering and readable axes.

Loaded and validated:

- SciFact: 809 train, 300 raw dev and 150 previously inspected dev-comparison records.
- Frozen Model A numerical matrix: **809 × 37**, with schema/order and the saved matrix hash matched.
- FEVER: official dev release and the original locked 300-case sample; complete gold evidence for S/R, absent gold evidence for NEI. Release counts (6,666/class) and selected counts (100/class) are shown separately.
- FEVERFact: original 200-case sample, 771 gold atomic claims, saved Baseline/V1/V2 outputs and the separate fixed 40-case assistant qualitative/hybrid subset.

Useful descriptive findings: SciFact labels are uneven (332 support, 173 contradiction, 304 insufficient); FEVER's empty gold-evidence NEI condition is intentional; 192/200 FEVERFact source sentences have multiple gold claims. Embedding relevance and lexical coverage overlap across classes; feature correlations and length/count signals motivate shortcut caution, not causal claims. No frozen records, duplicates or outliers were removed.

The notebook uses repository-relative paths, saved data only, and no inference/model training. EDA dependencies remain in `notebooks/requirements-eda.txt`, outside production requirements. A public clone can view the executed figures, but full re-execution requires the documented ignored raw data and saved signal files. Missing resources raise an exact error. No synthetic replacements or new inference runs were used.

Execution command, from repository root after the documented kernel setup:

```powershell
notebooks/.venv/Scripts/python -m nbconvert --to notebook --execute --inplace notebooks/Project_Aegis_EDA.ipynb --ExecutePreprocessor.kernel_name=aegis-eda --ExecutePreprocessor.timeout=180
```

Use the direct module: the initial `-m jupyter nbconvert` attempt selected an unrelated Anaconda executable through PATH and failed. Direct `-m nbconvert` used the local EDA environment and completed. Windows emitted selector-thread and local kernel TCP-transport warnings; no notebook cell failed. The local kernel is not a publicly deployed service. Execution details and notebook hash are in `research_preview_notebook.json`.

## Independent evidence worksheet

[research/evidence_quality_review.csv](../research/evidence_quality_review.csv) contains 25 deterministic rows: the 13 saved structured demos and first 12 frozen NLI case IDs, each with one real saved evidence record or an explicit empty evidence field. Predictions, scores, source links and developer reference expectations are separate from the reviewer fields.

Subject, relation, argument/value, temporal applicability, reviewer verdict, confidence, identifier and notes are **all blank**. This prepares independent evaluation; it does not claim one occurred. See [annotation instructions](../research/README.md). The generator refuses to overwrite reviewer work. One-passage selection is a review convenience and may omit necessary multi-passage context; reviewers must consult originals/sources where needed.

## Validation

- Backend: **397 passed, 3 existing expected failures**, one Starlette/AnyIO deprecation warning. Ruff check, Ruff format check (96 files) and pip check passed.
- Frontend: **28 tests passed**, lint and production build passed. No new runtime dependency.
- Notebook: 16/16 code cells executed, 13 figures, zero cell errors; EDA environment pip check passed.
- Browser: all thirteen records rendered in development and production builds; zero API calls in saved mode; no external API traffic; no page errors; no horizontal overflow at 390 px width. A mocked production inspection retained REVIEW and threshold 0.75. Live developer cards were absent from the production build. See `research_preview_browser.json` and screenshots.
- Backend liveness: local `/api/health` returned HTTP 200, with zero provider observations. No retrieval/inference was triggered. Idle/startup RSS and peak were **66,715,648 bytes (~63.6 MiB)**. This is not a loaded-NLI/concurrency measurement; earlier local-NLI measurements around 440–510 MiB remain historical context. No new RAM requirement is claimed.
- Existing NLI expected failures remain visible: exposition/opening date, completion/opening date and state/national-capital relation confusion. The research preview does not repair or hide them.

![Mobile saved demonstration](figures/research_preview_mobile.png)

## Limitations and acceptance decision

All six preview deliverables are usable locally: saved demonstration, explanation display, executed notebook, blank review worksheet, updated README and validated checks. **GO for a local research preview; no production reliability claim or model promotion.**

Critical research blockers remain: the frozen structured evaluation is 0/30 due to maxlag, assisted benchmark selections do not exist, and production BART still needs available hosted inference credits. None prevents the offline demonstration. Local-NLI false entailments, limited relation coverage, conservative abstention, unresolved entity collisions, uncalibrated scores and lack of independent annotations remain important limitations. Groq/Cloudflare free-tier limits still apply to optional live mode.

No frozen model, threshold, benchmark label/result, extraction behavior, production rule authority, experimental endpoint restriction or backend serving source was changed. No commit, push or deployment occurred. The exact source/artifact change list and security/frozen-file checks are in `research_preview_validation.json`.
