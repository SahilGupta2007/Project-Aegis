from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from app.text import coverage
from benchmarks.claim_extraction.human_audit import REVIEWERS, select_audit_rows

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "benchmark_results" / "claim_extraction"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_rows(label: str) -> list[dict]:
    path = OUTPUT / f"{label}_predictions.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def selected_ids(baseline: list[dict]) -> list[str]:
    existing = OUTPUT / "manual_audit_labels.csv"
    if existing.exists():
        with existing.open(encoding="utf-8", newline="") as handle:
            return [row["example_id"] for row in csv.DictReader(handle)]
    return [row["example_id"] for row, _ in select_audit_rows(baseline)]


def write_audit(baseline: list[dict], improved: list[dict], v2: list[dict]) -> None:
    versions = {
        "baseline": {row["example_id"]: row for row in baseline},
        "v1": {row["example_id"]: row for row in improved},
        "v2": {row["example_id"]: row for row in v2},
    }
    ids = selected_ids(baseline)
    markdown = [
        "# Claim-extraction V2 manual audit",
        "",
        "The same deterministic examples used by the existing audit are shown side by side. "
        "No reviewer judgment is generated here.",
        "",
    ]
    csv_fields = [
        "example_id",
        "source_text",
        "gold_claims_json",
        "baseline_predicted_claims_json",
        "v1_predicted_claims_json",
        "v2_predicted_claims_json",
        "v2_failure_categories_json",
    ] + [f"{reviewer}_{field}" for reviewer in REVIEWERS for field in ("overall", "note")]
    csv_rows = []
    for number, example_id in enumerate(ids, 1):
        base = versions["baseline"][example_id]
        v1 = versions["v1"].get(example_id, {})
        current = versions["v2"].get(example_id, {})
        markdown.extend(
            [
                f"## {number}. {example_id} — {base['source']}",
                "",
                f"Source/context: {base['source_text']}",
                "",
                "Gold claims:",
                *[f"- {claim}" for claim in base["gold_claims"]],
                "",
                "Baseline predictions:",
                *[f"- {claim['text']}" for claim in base["predicted_claims"]],
                "",
                "V1 predictions:",
                *[f"- {json.dumps(claim, ensure_ascii=False)}" for claim in v1.get("predicted_claims", [])],
                "",
                "V2 predictions and provenance:",
                *[
                    f"- {json.dumps(claim, ensure_ascii=False)}"
                    for claim in current.get("predicted_claims", [])
                ],
                "",
                "V2 automated diagnostics: "
                + json.dumps(
                    {
                        "matching": current.get("matching"),
                        "failure_categories": current.get("failure_categories", []),
                        "discard_reasons": current.get("discard_reasons", []),
                    },
                    ensure_ascii=False,
                ),
                "",
                "Human review: _faithfulness / atomicity / coverage / precision / duplication:_",
                "",
            ]
        )
        csv_rows.append(
            {
                "example_id": example_id,
                "source_text": base["source_text"],
                "gold_claims_json": json.dumps(base["gold_claims"], ensure_ascii=False),
                "baseline_predicted_claims_json": json.dumps(base["predicted_claims"], ensure_ascii=False),
                "v1_predicted_claims_json": json.dumps(v1.get("predicted_claims", []), ensure_ascii=False),
                "v2_predicted_claims_json": json.dumps(
                    current.get("predicted_claims", []), ensure_ascii=False
                ),
                "v2_failure_categories_json": json.dumps(
                    current.get("failure_categories", []), ensure_ascii=False
                ),
            }
        )
    (OUTPUT / "manual_audit_v2.md").write_text("\n".join(markdown), encoding="utf-8")
    with (OUTPUT / "manual_audit_v2.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_fields)
        writer.writeheader()
        for row in csv_rows:
            writer.writerow(row)


def percentage(value: float) -> str:
    return f"{value:.2%}"


def write_report(summaries: dict[str, dict], rows: dict[str, list[dict]]) -> None:
    metrics = (
        "claim_precision",
        "claim_recall",
        "claim_f1",
        "claim_count_mae",
        "claim_count_ratio",
        "over_extraction_rate",
        "under_extraction_rate",
        "duplicate_rate",
        "zero_claim_rate",
        "retry_rate",
        "structured_output_failure_rate",
        "extraction_failure_rate",
        "grounding_warning_rate",
    )
    table = ["| Metric | Baseline | V1 | V2 |", "|---|---:|---:|---:|"]
    for metric in metrics:
        values = [summaries[label].get(metric, 0) for label in ("baseline", "improved", "v2")]
        rendered = [
            f"{value:.3f}" if "mae" in metric or "ratio" in metric else percentage(value) for value in values
        ]
        table.append(f"| {metric} | {rendered[0]} | {rendered[1]} | {rendered[2]} |")
    v2_rows = rows["v2"]
    categories = Counter(value for row in v2_rows for value in row.get("failure_categories", []))
    discards = Counter(value for row in v2_rows for value in row.get("discard_reasons", []))
    coverage_rates = {}
    for label, items in rows.items():
        warnings = [
            coverage(row["source_text"], [claim["text"] for claim in row["predicted_claims"]])[1]
            for row in items
        ]
        coverage_rates[label] = sum(warnings) / len(warnings)
    report = [
        "# Claim-extraction V2 experiment report",
        "",
        "Status: EXPERIMENTAL. The same 200 FEVERFact examples and seed 42 were used. FEVERFact "
        "supplied no conversational user prompt; V2 received an empty prompt and the unchanged source "
        "title plus target sentence as answer text.",
        "",
        *table,
        "",
        "Lexical matching is approximate and is not semantic accuracy.",
        "",
        "## V2 diagnostics",
        "",
        f"- Failure-category occurrences: {dict(categories)}",
        f"- Discard reasons: {dict(discards)}",
        f"- Provenance failures/repairs: {summaries['v2']['provenance_failure_count']} / "
        f"{summaries['v2']['provenance_repair_count']}",
        f"- First-pass/retry-success/final-failure: "
        f"{percentage(summaries['v2']['first_pass_success_rate'])} / "
        f"{percentage(summaries['v2']['retry_success_rate'])} / "
        f"{percentage(summaries['v2']['extraction_failure_rate'])}",
        f"- Recomputed coverage-warning rates under the V2 heuristic: "
        f"baseline {percentage(coverage_rates['baseline'])}, V1 {percentage(coverage_rates['improved'])}, "
        f"V2 {percentage(coverage_rates['v2'])}.",
        "",
        "V2 recovered short-answer contextualization and reduced operational/schema failures, but "
        "FEVERFact recall and under-extraction worsened. It should not be frozen without human review "
        "and another coverage-focused revision.",
    ]
    (OUTPUT / "experiment_report_v2.md").write_text("\n".join(report) + "\n", encoding="utf-8")


def main() -> None:
    labels = ("baseline", "improved", "v2")
    rows = {label: read_rows(label) for label in labels}
    summaries = {label: read_json(OUTPUT / f"{label}_summary.json") for label in labels}
    write_audit(rows["baseline"], rows["improved"], rows["v2"])
    write_report(summaries, rows)


if __name__ == "__main__":
    main()
