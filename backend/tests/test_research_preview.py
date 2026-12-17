import csv

import pytest

from scripts.prepare_research_preview import REVIEW_FIELDS, worksheet_rows, write_worksheet


def test_annotation_fields_stay_blank_and_predictions_are_separate(tmp_path):
    fixtures = {
        "cases": [
            {
                "result": {
                    "claim": "Book was written by Author.",
                    "parsed": {"property_id": "P50"},
                    "subject": {"qid": "Q1"},
                    "statements": [],
                    "status": "STRUCTURED_INSUFFICIENT",
                    "reason": "No statement",
                }
            }
        ]
    }
    evaluation = {
        "cases": [
            {
                "id": "s01",
                "claim": "Claim.",
                "label": "SUPPORTED",
                "nli": {
                    "claims": [
                        {
                            "experimental_status": "SUPPORTED",
                            "reason": "decisive_entailment",
                            "evidence": [
                                {
                                    "snippet": "Actual saved text.",
                                    "url": "https://en.wikipedia.org/wiki/Example",
                                }
                            ],
                        }
                    ]
                },
            }
        ]
    }
    rows = worksheet_rows(fixtures, evaluation)
    assert len(rows) == 2 and all(r[k] == "" for r in rows for k in REVIEW_FIELDS)
    assert rows[1]["evidence_text"] == "Actual saved text."
    assert rows[1]["developer_reference_label"] == "SUPPORTED"
    assert rows[1]["reviewer_verdict"] == ""
    path = tmp_path / "review.csv"
    write_worksheet(path, rows)
    with path.open(encoding="utf-8-sig") as handle:
        assert len(list(csv.DictReader(handle))) == 2
    with pytest.raises(FileExistsError):
        write_worksheet(path, rows)
