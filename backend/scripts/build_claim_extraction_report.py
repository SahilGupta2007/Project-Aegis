from __future__ import annotations

import json
import re
from pathlib import Path

from benchmarks.claim_extraction.human_audit import (
    DIMENSIONS,
    ERROR_CATEGORIES,
    REVIEWERS,
    select_audit_rows,
    write_audit_csv,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "benchmark_results" / "claim_extraction"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def example_f1(row: dict) -> float:
    matched = len(row["matching"]["matches"])
    denominator = row["gold_claim_count"] + row["predicted_claim_count"]
    return 2 * matched / denominator if denominator else 1.0


def audit_rows(rows: list[dict], count: int = 40) -> list[dict]:
    usable = [row for row in rows if not row.get("provider_error")]
    groups = [
        sorted(usable, key=example_f1, reverse=True),
        sorted(usable, key=example_f1),
        sorted(
            usable,
            key=lambda row: abs(row["predicted_claim_count"] - row["gold_claim_count"]),
            reverse=True,
        ),
        [row for row in usable if row["suspicious_warnings"]],
        [row for row in usable if re.search(r"\b(and|but)\b|[,;:]", row["target_sentence"], re.I)],
    ]
    selected: dict[str, dict] = {}
    for group in groups:
        for row in group[:8]:
            selected.setdefault(row["example_id"], row)
    for row in usable:
        if len(selected) >= count:
            break
        selected.setdefault(row["example_id"], row)
    return list(selected.values())[:count]


def categories(row: dict) -> list[str]:
    result = list(row["suspicious_warnings"])
    if row["predicted_claim_count"] > row["gold_claim_count"]:
        result.append("claim_count_over")
    if row["predicted_claim_count"] < row["gold_claim_count"]:
        result.append("claim_count_under")
    if row["matching"]["unmatched_gold_indices"]:
        result.append("possible_omission_or_lexical_mismatch")
    if row["matching"]["unmatched_predicted_indices"]:
        result.append("possible_extra_or_lexical_mismatch")
    if row["duplicate_indices"]:
        result.append("near_duplicate")
    if re.search(r"\b(and|but)\b|[,;:]", row["target_sentence"], re.I):
        result.append("compound_source")
    return sorted(set(result))


def manual_audit(baseline: list[dict], improved: list[dict]) -> str:
    improved_by_id = {row["example_id"]: row for row in improved}
    sections = [
        "# Claim-extraction manual audit",
        "",
        "Deterministic 40-example subset: eight each from highest lexical F1, lowest F1, largest "
        "claim-count mismatch, diagnostic warnings, and compound sources, de-duplicated and filled "
        "in sample order. Automated labels are triage hints, not semantic judgments.",
        "",
    ]
    for index, row in enumerate(audit_rows(baseline), 1):
        improved_row = improved_by_id.get(row["example_id"])
        sections.extend(
            [
                f"## {index}. {row['example_id']} — {row['source']}",
                "",
                f"Source: {row['source_text']}",
                "",
                "Gold claims:",
                *[f"- {claim}" for claim in row["gold_claims"]],
                "",
                "Baseline predicted claims:",
                *[f"- {claim['text']}" for claim in row["predicted_claims"]],
                "",
                f"Automated matching: {json.dumps(row['matching'], ensure_ascii=False)}",
                "",
                f"Suspected categories: {', '.join(categories(row)) or 'none'}",
                "",
                (
                    "Improved result: not available for this example because Groq quota blocked the "
                    "post-fix pilot."
                    if not improved_row or improved_row.get("provider_error")
                    else "Improved predicted claims: "
                    + json.dumps(improved_row["predicted_claims"], ensure_ascii=False)
                ),
                "",
                "Human notes: _faithfulness / atomicity / coverage / precision / duplication:_",
                "",
            ]
        )
    return "\n".join(sections)


def report(baseline: dict, improved: dict) -> str:
    return f"""# Atomic factual claim-extraction experiment

## Dataset and protocol

FEVERFact from the research authors' repository (`aic-factcheck/claim_extraction`, commit `aa994ea19cad46698b3a3216e64eddc74e4c68a7`) contains 4,419 English examples and 16,998 claims: train 3,530/13,620 claims, validation 445/1,678, and test 444/1,700. Fields are `source`, `sentence`, `sentence_id`, `claims`, `claim_ids`, `sentence_context`, and `source_text`. No repository license was stated, so the release remains in gitignored cache only.

The benchmark uses `source` title plus the designated `sentence`, whose proposition set the gold claims target. A diagnostic smoke using all neighboring context was retained separately because it unfairly scored true neighbor facts as extras. The main sample is 200 test examples shuffled with seed 42. Matching uses normalized equality, token F1, ROUGE-L, and character similarity with a 0.62 threshold and greedy one-to-one assignment. This is approximate lexical matching, not semantic equivalence or human evaluation.

## Untouched baseline

The original extractor asked for factual assertions present in the answer, atomic conjunction splitting, factual/opinion typing, and exact-text de-duplication, but had no source provenance and no grounding guard.

- Precision: {baseline["claim_precision"]:.4f}
- Recall: {baseline["claim_recall"]:.4f}
- F1: {baseline["claim_f1"]:.4f}
- Gold/predicted claims: {baseline["gold_claim_count"]} / {baseline["predicted_claim_count"]}
- Claim-count MAE and ratio: {baseline["claim_count_mae"]:.3f} / {baseline["claim_count_ratio"]:.3f}
- Over/under-extraction: {baseline["over_extraction_rate"]:.1%} / {baseline["under_extraction_rate"]:.1%}
- Duplicate/zero-claim rates: {baseline["duplicate_rate"]:.1%} / {baseline["zero_claim_rate"]:.1%}
- Retry/structured-output failure: {baseline["retry_rate"]:.1%} / {baseline["structured_output_failure_rate"]:.1%}

Common automated/manual-review candidates are gold-granularity disagreement, list expansion into one claim per member, compound claims, paraphrases below the lexical threshold, occasional near-duplicates, and unsupported named entities or numbers. FEVERFact gold is not exhaustive: a predicted proposition can be entailed by the source yet absent from gold, so unmatched predictions are not automatically hallucinations.

## Extraction changes

Production answer generation and extraction now share a reusable `extract_claims(answer_text)` path. The extraction prompt explicitly forbids answering the earlier question, background knowledge, unstated inference, and answer correction; requires self-contained atomic propositions; preserves negation, modality, quantities, and dates; classifies opinions and future predictions conservatively; and removes duplicates. Each claim requires `source_sentence_index` and an exact-substring `source_quote`.

Provenance validation checks that the index exists and quote occurs in the answer. An index/quote alignment mismatch is retained only when the quote itself grounds the claim, flagged, and forces REVIEW. The fidelity guard discards near-duplicates and claims with unsupported entities/numbers or very low source overlap. It does not decide truth. Invalid output gets at most one controlled retry; a second failure becomes an empty warned extraction and REVIEW. Extraction warnings now take precedence over contradiction-based BLOCK. Verifier thresholds, verifier mode, learned models, SciFact artifacts, and frontend were not changed.

Hedging policy: empirical hedges such as “may reduce symptoms” remain factual only with the modal preserved; ungrounded future predictions such as “may land in the 2030s” are non-verifiable. Subjective statements are non-verifiable; instructions/questions yield no factual claims.

## Post-fix benchmark status

The fixed 200-example rerun is blocked by Groq rate/quota exhaustion. The current final-run artifact records {improved.get("examples_completed", 0)} completed examples and {improved.get("provider_failure_count", 0)} provider failure(s); no comparative improved metric is claimed. Earlier prompt-development smoke artifacts are retained and show why strict schema decoding and over-strict sentence/quote alignment were rejected. They are not presented as final improved results.

The special Eiffel Tower, Fleming, and Mars generation→extraction checks were attempted separately without retrieval or Hugging Face verification. Their artifact records provider availability and must not be interpreted as extraction results if no answer was returned.

At least 234 Groq request attempts are represented by the final baseline and diagnostic artifacts, plus the live-regression probe. This is a lower bound: early resume files replaced transient 429 rows, and the first diagnostic counter did not count every HTTP-400 fallback attempt. The exact total therefore cannot be reconstructed honestly. The final baseline itself required 200 successful extraction responses. Repeated 429 responses eventually became persistent and blocked all final improved/live requests.

Future improved-run accounting is durable and prospective: successful, failed, rate-limited, retry, and total attempts are persisted after each batch. The existing one-row improved failure predates this accounting, so its historical-attempt flag is false and no exact old total is claimed. Run metadata fixes the dataset commit, ordered 200-example sample and SHA-256, seed 42, extractor prompt version/hash, grounding-guard version, claim limit, matcher version/0.62 threshold, and Groq model. Resume rejects mismatches and will not append current output to the historical baseline. A 429 is saved with any provider `Retry-After` value and terminates the run without an automatic retry storm.

## Manual-audit observations

The original 40-case Markdown audit is preserved separately. The replacement deterministic 40-case packet covers high/low lexical scores; exact, over-, and under-counts; duplicates; compound/long and short/simple inputs; numeric/entity cases; and possible fine-grained predictions. Its CSV provides independent reviewer A/B fields for faithfulness, atomicity, coverage, duplication, overall acceptability, notes, and the requested error categories. All fields remain blank: no human judgment or second reviewer was fabricated. Accordingly all human rates and agreement denominators are currently zero/null. The scoring script computes per-reviewer rates and paired raw agreement once real labels exist.

## Verification and changed files

An isolated `backend/.venv` now uses Python 3.13.13 at `backend/.venv/Scripts/python.exe`, with `include-system-site-packages = false` and user-site disabled. The previous failure came from running in the shared `D:\\anaconda3` base environment rather than a virtual environment. Runtime dependencies are FastAPI/Uvicorn/Pydantic Settings/httpx/NumPy; dev dependencies are pytest/pytest-asyncio/Ruff; research-only dependencies are scikit-learn/joblib. No neural/local-model dependency was added.

In the isolated environment, `python -m pytest -q`: 145 passed (2 third-party deprecation warnings). `ruff check .`: passed. `ruff format --check .`: passed. `python -m pip check`: passed. Offline tests exercise compound/single/hedged/negated/numeric claims, exact and repeated quotes, accent normalization, source mapping, unsupported entity/number discards, duplicate and count guards, one-retry/degraded transitions, malformed output, and REVIEW-over-BLOCK through both rule and optional risk-ranking paths. No frontend files changed, so frontend commands were not run.

Changed production files: `app/claim_extraction.py`, `app/providers.py`, `app/pipeline.py`, `app/schemas.py`, and `app/verifier.py`. Added benchmark tooling under `benchmarks/claim_extraction/`, the benchmark/report/live scripts, and extraction tests. Existing SciFact and learned-verifier source/results were not modified after snapshot `d9210328d1fe0ed95ee5b0ca514154d68c7fd6af`.

## Interpretation and next experiment

The production path is now structurally safer: claims without adequate answer grounding are discarded and extraction uncertainty cannot cause a confident BLOCK. Whether recall/atomicity improved on FEVERFact remains unmeasured because the provider quota prevented the matched rerun. Once Groq quota resets, resume the frozen 200-example improved run without changing the sample or prompt, run the three live regressions, and have a developer complete the 40-case manual audit before any further tuning.
"""


def structured_manual_audit(baseline: list[dict], improved: list[dict]) -> str:
    improved_by_id = {row["example_id"]: row for row in improved if not row.get("provider_error")}
    sections = [
        "# Claim-extraction manual audit",
        "",
        "Deterministic 40-example stratified subset covering high/low lexical scores; exact, over-, "
        "and under-counts; duplicates; compound/long and short/simple sources; numeric/entity cases; "
        "and possible fine-grained predictions. Selection reasons are triage hints, not labels.",
        "",
        "Enter machine-readable labels in `manual_audit_labels.csv`. All reviewer fields start blank; "
        "no judgment was generated automatically.",
        "",
    ]
    for index, (row, reasons) in enumerate(select_audit_rows(baseline), 1):
        improved_row = improved_by_id.get(row["example_id"])
        sections.extend(
            [
                f"## {index}. {row['example_id']} — {row['source']}",
                "",
                f"Source: {row['source_text']}",
                "",
                "Gold claims:",
                *[f"- {claim}" for claim in row["gold_claims"]],
                "",
                "Baseline predicted claims:",
                *[f"- {claim['text']}" for claim in row["predicted_claims"]],
                "",
                "Improved predicted claims:",
                *(
                    [f"- {claim['text']}" for claim in improved_row["predicted_claims"]]
                    if improved_row
                    else ["- Not available (provider quota blocked the matched rerun)."]
                ),
                "",
                f"Automated matching: {json.dumps(row['matching'], ensure_ascii=False)}",
                "",
                f"Selection reasons: {', '.join(reasons)}",
                "",
            ]
        )
        for reviewer in REVIEWERS:
            sections.extend([f"### {reviewer.replace('_', ' ').title()}", ""])
            for dimension, labels in DIMENSIONS.items():
                sections.append(f"- {dimension}: " + " / ".join(f"[ ] {label}" for label in labels))
            sections.extend(
                [
                    "- error categories: " + " / ".join(f"[ ] {value}" for value in ERROR_CATEGORIES),
                    "- note:",
                    "",
                ]
            )
    return "\n".join(sections)


def main() -> None:
    baseline_summary = read_json(OUTPUT / "baseline_summary.json")
    improved_summary = read_json(OUTPUT / "improved_summary.json")
    baseline_rows = read_jsonl(OUTPUT / "baseline_predictions.jsonl")
    improved_rows = read_jsonl(OUTPUT / "improved_predictions.jsonl")
    (OUTPUT / "manual_audit.md").write_text(
        structured_manual_audit(baseline_rows, improved_rows), encoding="utf-8"
    )
    write_audit_csv(OUTPUT / "manual_audit_labels.csv", baseline_rows, improved_rows)
    (OUTPUT / "experiment_report.md").write_text(report(baseline_summary, improved_summary), encoding="utf-8")


if __name__ == "__main__":
    main()
