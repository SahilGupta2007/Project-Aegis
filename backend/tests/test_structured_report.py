import hashlib
import json

from app.structured_verification import StructuredVerifier
from scripts import report_structured_verification as report
from scripts.report_structured_verification import SavedEntities, reference_status, scored


def test_reference_records_do_not_imply_external_validation():
    assert reference_status({"references": []}) == "unreferenced"
    assert (
        reference_status({"references": [{"snaks": {"P143": [], "P813": []}}]})
        == "import_or_retrieval_only_no_external_reference"
    )
    assert (
        reference_status({"references": [{"snaks": {"P854": []}}]})
        == "external_reference_record_not_independently_checked"
    )


def test_report_metrics_preserve_precision_and_coverage_denominators():
    result = scored(
        [
            {"label": "SUPPORTED", "prediction": "SUPPORTED"},
            {"label": "SUPPORTED", "prediction": "INSUFFICIENT_EVIDENCE"},
            {"label": "CONTRADICTED", "prediction": "INSUFFICIENT_EVIDENCE"},
        ],
        "prediction",
    )
    assert result["supported_precision"] == 1
    assert result["supported_recall"] == 0.5
    assert result["contradicted_precision"] is None
    assert result["resolved_coverage"] == 1 / 3
    assert result["reference_label_match_rate"] == 1 / 3


async def test_fixture_replay_is_same_policy_without_network():
    fixture = {
        "subject": {"qid": "Q1", "label": "Work"},
        "object": {"qid": "Q2", "label": "Author"},
        "statements": [
            {
                "id": "Q1$fixture",
                "rank": "normal",
                "snaktype": "value",
                "value": {"id": "Q2"},
                "qualifiers": {},
                "references": [],
            }
        ],
    }
    result = await StructuredVerifier(SavedEntities(fixture)).verify("Work was not written by Author.")
    assert result["status"] == "STRUCTURED_CONTRADICTED"
    assert result["statements"][0]["source_url"] == "https://www.wikidata.org/wiki/Q1#Q1-fixture"
    assert result["production_decision_authority"] is False


async def test_public_fixture_demo_does_not_require_ignored_raw_capture(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "RESULTS_ROOT", tmp_path)
    monkeypatch.setattr(report, "OUTPUT", tmp_path)
    policy_hash = hashlib.sha256((report.ROOT / "app/structured_verification.py").read_bytes()).hexdigest()
    (tmp_path / "run_metadata.json").write_text(json.dumps({"implementation_sha256": policy_hash}))
    fixture = {
        "claim": "Work was written by Author.",
        "status": "STRUCTURED_SUPPORTED",
        "subject": {"qid": "Q1", "label": "Work"},
        "object": {"qid": "Q2", "label": "Author"},
        "statements": [
            {
                "id": "Q1$fixture",
                "rank": "normal",
                "snaktype": "value",
                "value": {"id": "Q2"},
                "qualifiers": {},
                "references": [],
            }
        ],
    }
    (tmp_path / "demonstration_fixtures.json").write_text(
        json.dumps(
            {
                "source_sha256": "original-capture-hash",
                "cases": [{"claim": fixture["claim"], "original_request_id": "saved-id", "result": fixture}],
            }
        )
    )
    result = await report.demonstration_pack()
    assert result["network_requests"] == 0
    assert result["cases"][0]["replay_status_unchanged"]
    assert result["cases"][0]["original_request_id"] == "saved-id"
