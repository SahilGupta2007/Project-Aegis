# Independent evidence-quality review worksheet

`evidence_quality_review.csv` is **ready for future review, not a completed independent evaluation**. All eight reviewer columns are blank. No Codex judgments were substituted.

The fixed 25 rows contain the 13 saved assisted structured demonstrations and the first 12 IDs of the frozen local-NLI comparison. Each row contains one evidence record: first matching structured statement (otherwise first available), or first selected Wikipedia passage. Missing evidence stays empty. Selection was deterministic, not based on correctness. This is a small convenience worksheet, not a representative sample or the complete evidence context; consult linked sources and original traces when necessary.

The structured evidence column is an exact JSON record of subject/property/statement metadata, not an invented prose quotation. NLI evidence is the saved retrieved snippet. QIDs in structured claims were previously developer-selected; no independent entity validation has happened. Historical retrieval times were not recorded and remain blank. External reference status is descriptive; reference contents were not independently checked.

## Reviewer fields

| Column | Suggested values | Question |
| --- | --- | --- |
| `subject_match` | MATCH / MISMATCH / UNCERTAIN / NOT_APPLICABLE | Does the evidence concern the exact claimed subject? |
| `relation_match` | MATCH / MISMATCH / UNCERTAIN / NOT_APPLICABLE | Does it establish the requested relation, rather than a related one? |
| `argument_value_match` | MATCH / MISMATCH / UNCERTAIN / NOT_APPLICABLE | Are the object/entity/date/quantity and precision applicable? |
| `temporal_applicability` | APPLICABLE / INAPPLICABLE / UNCERTAIN / NOT_APPLICABLE | Do qualifiers and time scope apply? |
| `reviewer_verdict` | SUPPORTS / CONTRADICTS / INSUFFICIENT | What does this evidence establish for the full original claim? |
| `annotation_confidence` | HIGH / MEDIUM / LOW | How certain is this annotation? |
| `reviewer_id` | Reviewer-chosen identifier | Who performed the review? |
| `reviewer_notes` | Free text | Missing context, references consulted, uncertainty, or disagreement |

`model_prediction`, `model_reason`, `model_scores` and `developer_reference_label` are separate from the reviewer fields. The frozen 30-case expectations are **developer-authored**, not independent human annotations. A model prediction or matching Wikidata statement is not automatically correct. Missing statements are not proof of falsity; import-only reference records are not independent corroboration.

Review evidence before consulting model outputs where feasible. Record external sources in notes if used. Multiple reviewers should keep separate copies; no inter-rater agreement is claimed. The generator (`backend/scripts/prepare_research_preview.py`) refuses to overwrite an existing worksheet.
