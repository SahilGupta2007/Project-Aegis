import csv
import json

import pytest

from benchmarks.claim_extraction.human_audit import score_audit, write_audit_csv
from scripts.check_environment import environment_report


def row(example_id="one", predicted=1, gold=1, **kwargs):
    value = {
        "example_id": example_id,
        "source_text": "The tower opened in 1889.",
        "target_sentence": "The tower opened in 1889.",
        "gold_claims": ["The tower opened in 1889."] * gold,
        "predicted_claims": [{"text": "The tower opened in 1889."}] * predicted,
        "gold_claim_count": gold,
        "predicted_claim_count": predicted,
        "matching": {
            "matches": [{}] * min(gold, predicted),
            "unmatched_gold_indices": list(range(predicted, gold)),
            "unmatched_predicted_indices": list(range(gold, predicted)),
        },
        "duplicate_indices": [],
        "provider_error": None,
    }
    value.update(kwargs)
    return value


def test_audit_template_is_stratified_and_unjudged(tmp_path):
    rows = [
        row("exact"),
        row("over", predicted=2),
        row("under", predicted=0),
        row("duplicate", predicted=2, duplicate_indices=[1]),
    ]
    path = tmp_path / "audit.csv"
    write_audit_csv(path, rows, [], count=4)
    with path.open(encoding="utf-8", newline="") as handle:
        audit_rows = list(csv.DictReader(handle))
    assert len(audit_rows) == 4
    assert all(not item["reviewer_a_overall"] for item in audit_rows)
    assert {item["example_id"] for item in audit_rows} == {"exact", "over", "under", "duplicate"}


def test_human_metrics_and_two_reviewer_agreement(tmp_path):
    path = tmp_path / "audit.csv"
    write_audit_csv(path, [row()], [], count=1)
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
        fieldnames = list(rows[0])
    rows[0].update(
        {
            "reviewer_a_faithfulness": "all_asserted",
            "reviewer_a_atomicity": "atomic",
            "reviewer_a_coverage": "complete",
            "reviewer_a_duplication": "none",
            "reviewer_a_overall": "acceptable",
            "reviewer_b_faithfulness": "unsupported_added",
            "reviewer_b_atomicity": "atomic",
            "reviewer_b_coverage": "complete",
            "reviewer_b_duplication": "none",
            "reviewer_b_overall": "questionable",
            "reviewer_b_categories": "MODEL_EXTRA_FACT",
        }
    )
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    result = score_audit(path)
    assert result["reviewers"]["reviewer_a"]["overall_acceptable_extraction_rate"] == 1
    assert result["reviewers"]["reviewer_a"]["duplicate_error_rate"] == 0
    assert result["agreement"]["atomicity"]["raw_agreement_rate"] == 1
    assert result["agreement"]["faithfulness"]["raw_agreement_rate"] == 0


def test_invalid_human_label_is_rejected(tmp_path):
    path = tmp_path / "audit.csv"
    write_audit_csv(path, [row()], [], count=1)
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
        fieldnames = list(rows[0])
    rows[0]["reviewer_a_faithfulness"] = "maybe"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError):
        score_audit(path)


def test_environment_report_sanitizes_secrets(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "never-print-this-value")
    report = environment_report()
    rendered = json.dumps(report)
    assert report["configuration"]["groq_api_key_configured"] is True
    assert "never-print-this-value" not in rendered
