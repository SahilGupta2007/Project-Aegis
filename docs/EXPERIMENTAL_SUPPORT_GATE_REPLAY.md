# Experimental support-relation gate: offline replay

This is a **one-pass diagnostic, not a policy change**. The fixed 36-case retrieval validation set has assistant-authored source-grounded reference labels (nine development, 27 held-out), not independent human annotations. All evidence and NLI scores came from saved `retrieval_improvement/predictions.jsonl` and `retrieval_isolation/predictions.jsonl`; no provider request or model inference was made.

## Predeclared candidate

For an existing experimental `SUPPORTED` result only, retain support if at least one saved passage already has NLI entailment ≥ **0.60**, lexical overlap ≥ **0.30**, and passes the existing `select_evidence` subject/relation eligibility check. Otherwise change only that result to `INSUFFICIENT_EVIDENCE`. This reuses the current relation synonyms (for example, *wrote* and *novel* map to authorship) rather than requiring the exact verb. It does **not** change NLI weights, the 0.60/0.98/0.30 thresholds, retrieval, evidence budgets, contradiction decisions, or the broad uncertainty guard.

Direct offline probes: “built for the 1889 exposition” and “completed in 1889” fail the opening-relation gate; “officially opened in 1889” passes. “Pride and Prejudice is a novel by Jane Austen” passes the authorship paraphrase. **“Sydney is the capital of New South Wales and a city in Australia” still passes** for the national-capital claim: a relation token plus subject and incidental country mention do not establish the correct relation argument.

## Frozen-case impact

| Saved arm / split | Cases | Changed to abstain | Reference-labeled false supports before → after | Reference-labeled supports lost | Abstentions before → after | Contradictions before → after |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| Baseline / development | 9 | `d04` (World War II) | 0 → 0 | 1 | 6 → 7 | 1 → 1 |
| Baseline / held-out | 27 | none | 1 → 1 | 0 | 18 → 18 | 3 → 3 |
| Corrected extract / development | 9 | `d01` (Eiffel) | 0 → 0 | 1 | 3 → 4 | 3 → 3 |
| Corrected extract / held-out | 27 | none | 1 → 1 | 0 | 16 → 16 | 5 → 5 |

The `d01` Eiffel claim is factually true under the reference label, but its saved selected “completed/built for 1889” passages do **not** entail the precise opening date. Abstention there prevents an **evidence-invalid support**, although reference-label recall counts it as a support lost. The baseline `d04` World War II support is a genuinely useful support lost. The known held-out `h13` Sydney false national-capital support remains in both arms. No reference-labeled false support is removed. False contradiction counts are unchanged by construction because only existing support decisions are gated. This small clustered sample cannot establish population rates.

## Decision

**Reject this candidate for integration.** It catches the temporal-association example, but fails the other known false-support family and sacrifices a valid support. Exact relation-word matching is not a sufficient semantic argument check. Do not switch to `candidate_v1` wholesale: prior fixed-case comparisons showed its support recall and abstention trade-offs. A future separately authorized passage-attribution study would need to validate subject, relation, and *relation argument* together on source text and check paraphrase recall before any experimental-policy change. Production rules remain authoritative.
