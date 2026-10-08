from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path

DIMENSIONS = {
    "faithfulness": ("all_asserted", "unsupported_added"),
    "atomicity": ("atomic", "partially_compound", "severely_compound"),
    "coverage": ("complete", "partial", "major_omission"),
    "duplication": ("none", "duplicate_or_overlapping"),
    "overall": ("acceptable", "questionable", "unacceptable"),
}
ERROR_CATEGORIES = (
    "MODEL_EXTRA_FACT",
    "MODEL_OVER_DECOMPOSITION",
    "MODEL_UNDER_DECOMPOSITION",
    "MODEL_OMISSION",
    "GOLD_COARSENESS",
    "DUPLICATION",
    "PROVENANCE_FAILURE",
)
REVIEWERS = ("reviewer_a", "reviewer_b")


def _f1(row: dict) -> float:
    matched = len(row["matching"]["matches"])
    denominator = row["gold_claim_count"] + row["predicted_claim_count"]
    return 2 * matched / denominator if denominator else 1.0


def select_audit_rows(rows: list[dict], count: int = 40) -> list[tuple[dict, list[str]]]:
    usable = [row for row in rows if not row.get("provider_error")]
    ranked = {
        "high_lexical_score": sorted(usable, key=lambda row: (-_f1(row), row["example_id"])),
        "low_lexical_score": sorted(usable, key=lambda row: (_f1(row), row["example_id"])),
        "exact_count": [row for row in usable if row["predicted_claim_count"] == row["gold_claim_count"]],
        "over_extraction": [row for row in usable if row["predicted_claim_count"] > row["gold_claim_count"]],
        "under_extraction": [row for row in usable if row["predicted_claim_count"] < row["gold_claim_count"]],
        "duplicate": [row for row in usable if row.get("duplicate_indices")],
        "compound_or_long": [
            row
            for row in usable
            if re.search(r"\b(and|but)\b|[,;:]", row["target_sentence"], re.I)
            or len(row["target_sentence"].split()) >= 30
        ],
        "short_simple": [
            row
            for row in usable
            if len(row["target_sentence"].split()) <= 12
            and not re.search(r"\b(and|but)\b|[,;:]", row["target_sentence"], re.I)
        ],
        "number_date_or_entity": [
            row
            for row in usable
            if re.search(r"\b\d{2,4}\b|\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+", row["source_text"])
        ],
        "possible_fine_grained_prediction": [
            row
            for row in usable
            if row["predicted_claim_count"] > row["gold_claim_count"]
            and row["matching"]["unmatched_predicted_indices"]
        ],
    }
    selected: dict[str, tuple[dict, list[str]]] = {}
    per_stratum = max(1, count // len(ranked))
    for reason, group in ranked.items():
        for row in group[:per_stratum]:
            if row["example_id"] in selected:
                selected[row["example_id"]][1].append(reason)
            else:
                selected[row["example_id"]] = (row, [reason])
    for row in sorted(usable, key=lambda item: item["example_id"]):
        if len(selected) >= count:
            break
        selected.setdefault(row["example_id"], (row, ["deterministic_fill"]))
    return list(selected.values())[:count]


def audit_fieldnames() -> list[str]:
    fields = [
        "example_id",
        "source_text",
        "gold_claims_json",
        "baseline_predicted_claims_json",
        "improved_predicted_claims_json",
        "automated_matching_json",
        "selection_reasons",
    ]
    for reviewer in REVIEWERS:
        fields.extend(f"{reviewer}_{dimension}" for dimension in DIMENSIONS)
        fields.extend((f"{reviewer}_categories", f"{reviewer}_note"))
    return fields


def write_audit_csv(path: Path, baseline: list[dict], improved: list[dict], count: int = 40) -> None:
    improved_by_id = {row["example_id"]: row for row in improved if not row.get("provider_error")}
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=audit_fieldnames())
        writer.writeheader()
        for row, reasons in select_audit_rows(baseline, count):
            improved_row = improved_by_id.get(row["example_id"])
            output = {
                "example_id": row["example_id"],
                "source_text": row["source_text"],
                "gold_claims_json": json.dumps(row["gold_claims"], ensure_ascii=False),
                "baseline_predicted_claims_json": json.dumps(row["predicted_claims"], ensure_ascii=False),
                "improved_predicted_claims_json": json.dumps(
                    improved_row["predicted_claims"] if improved_row else [], ensure_ascii=False
                ),
                "automated_matching_json": json.dumps(row["matching"], ensure_ascii=False),
                "selection_reasons": ";".join(reasons),
            }
            output.update({field: "" for field in audit_fieldnames() if field not in output})
            writer.writerow(output)


def _validate_labels(row: dict, reviewer: str) -> None:
    for dimension, allowed in DIMENSIONS.items():
        value = row[f"{reviewer}_{dimension}"].strip()
        if value and value not in allowed:
            raise ValueError(f"Invalid {reviewer} {dimension} label: {value}")
    categories = {value for value in row[f"{reviewer}_categories"].split(";") if value}
    invalid = categories - set(ERROR_CATEGORIES)
    if invalid:
        raise ValueError(f"Invalid {reviewer} categories: {sorted(invalid)}")


def score_audit(path: Path) -> dict:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for reviewer in REVIEWERS:
            _validate_labels(row, reviewer)

    result: dict = {"example_count": len(rows), "reviewers": {}, "agreement": {}}
    metrics = {
        "faithfulness": ("faithfulness_rate", "all_asserted"),
        "atomicity": ("atomicity_acceptance_rate", "atomic"),
        "coverage": ("coverage_acceptance_rate", "complete"),
        "duplication": ("duplicate_error_rate", "duplicate_or_overlapping"),
        "overall": ("overall_acceptable_extraction_rate", "acceptable"),
    }
    for reviewer in REVIEWERS:
        reviewer_result = {}
        for dimension, (metric_name, counted_label) in metrics.items():
            values = [row[f"{reviewer}_{dimension}"].strip() for row in rows]
            labeled = [value for value in values if value]
            reviewer_result[f"{dimension}_labeled_count"] = len(labeled)
            reviewer_result[metric_name] = (
                sum(value == counted_label for value in labeled) / len(labeled) if labeled else None
            )
        category_counts: dict[str, int] = defaultdict(int)
        for row in rows:
            for category in filter(None, row[f"{reviewer}_categories"].split(";")):
                category_counts[category] += 1
        reviewer_result["category_counts"] = dict(sorted(category_counts.items()))
        result["reviewers"][reviewer] = reviewer_result

    for dimension in DIMENSIONS:
        pairs = [
            (row[f"reviewer_a_{dimension}"].strip(), row[f"reviewer_b_{dimension}"].strip()) for row in rows
        ]
        pairs = [(left, right) for left, right in pairs if left and right]
        result["agreement"][dimension] = {
            "paired_count": len(pairs),
            "raw_agreement_rate": (
                sum(left == right for left, right in pairs) / len(pairs) if pairs else None
            ),
        }
    return result
