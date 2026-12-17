"""Create a small blank evidence-review worksheet from saved public traces. No API calls."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAVED = ROOT / "backend/benchmark_results/structured_verification/evaluation_final"
REVIEW_FIELDS = (
    "subject_match",
    "relation_match",
    "argument_value_match",
    "temporal_applicability",
    "reviewer_verdict",
    "annotation_confidence",
    "reviewer_id",
    "reviewer_notes",
)


def worksheet_rows(fixtures, evaluation):
    rows = []
    for index, demo in enumerate(fixtures["cases"], 1):
        result = demo["result"]
        statements = result["statements"]
        selected = next((s for s in statements if s["matches"]), statements[0] if statements else {})
        rows.append(
            {
                "review_id": f"structured-{index:02}",
                "claim": result["claim"],
                "evidence_text": json.dumps(
                    {
                        "subject": result["subject"],
                        "property": result["parsed"]["property_id"],
                        "statement": selected,
                    },
                    ensure_ascii=False,
                )
                if selected
                else "",
                "source_url": selected.get("source_url", (result.get("subject") or {}).get("url", "")),
                "evidence_origin": "saved historical Wikidata statement; developer-selected entities",
                "retrieved_at": demo.get("original_retrieved_at") or "",
                "reference_status": selected.get("reference_status", "No statement record"),
                "verification_method": "structured",
                "model_prediction": result["status"],
                "model_reason": result["reason"],
                "model_scores": "",
                "developer_reference_label": "",
            }
        )
    # First twelve original IDs, no outcome-based selection or new semantic labels.
    for case in evaluation["cases"][:12]:
        claims = (case.get("nli") or {}).get("claims", [])
        claim = claims[0] if claims else {}
        evidence = claim.get("evidence", [])
        selected = evidence[0] if evidence else {}
        rows.append(
            {
                "review_id": f"nli-{case['id']}",
                "claim": case["claim"],
                "evidence_text": selected.get("snippet", ""),
                "source_url": selected.get("url") or "",
                "evidence_origin": "saved baseline Wikipedia retrieval; first selected passage",
                "retrieved_at": "",
                "reference_status": "Article attribution; external references not checked",
                "verification_method": "local_nli",
                "model_prediction": claim.get("experimental_status", "NOT_EVALUATED"),
                "model_reason": claim.get("reason", ""),
                "model_scores": json.dumps(selected.get("local_nli", {})),
                "developer_reference_label": case["label"],
            }
        )
    return [{**row, **dict.fromkeys(REVIEW_FIELDS, "")} for row in rows]


def write_worksheet(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError("Existing review worksheet preserved; do not overwrite reviewer work")
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    rows = worksheet_rows(
        json.loads((SAVED / "demonstration_fixtures.json").read_text(encoding="utf-8")),
        json.loads((SAVED / "case_results.json").read_text(encoding="utf-8")),
    )
    output = ROOT / "research/evidence_quality_review.csv"
    write_worksheet(output, rows)
    print(f"Created {output.relative_to(ROOT).as_posix()}: {len(rows)} rows; all reviewer fields blank.")


if __name__ == "__main__":
    main()
