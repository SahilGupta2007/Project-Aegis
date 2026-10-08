"""Offline checks for FEVER's released label, evidence, sample, and metric rules."""

import json
import zipfile

import pytest

from benchmarks.cache import BenchmarkCache
from benchmarks.fever import LABELS, FeverRecord, parse_record, resolve_evidence, sample
from benchmarks.learned import FEATURE_NAMES, FEATURE_SCHEMA_VERSION, extract_features
from scripts.run_fever_cross_domain import chosen_rows, fixed_sample, read_jsonl, score


def claim(label, groups, example_id=1):
    return {"id": example_id, "claim": "A claim.", "label": label, "evidence": groups}


def test_explicit_labels_and_nei_absence():
    assert LABELS == {
        "SUPPORTS": "SUPPORTED",
        "REFUTES": "CONTRADICTED",
        "NOT ENOUGH INFO": "INSUFFICIENT_EVIDENCE",
    }
    record = parse_record(claim("NOT ENOUGH INFO", [[[7, None, None, None]]]))
    assert record.evidence == ()
    with pytest.raises(ValueError, match="Unknown FEVER label"):
        parse_record(claim("UNKNOWN", []))
    with pytest.raises(ValueError, match="unexpected gold evidence"):
        parse_record(claim("NOT ENOUGH INFO", [[[1, 2, "Page", 0]]]))


def test_one_complete_multisentence_set_without_mixing():
    record = parse_record(
        claim(
            "REFUTES",
            [
                [[1, 1, "A", 0], [1, 2, "B", 3]],
                [[2, 3, "C", 1], [2, 4, "D", 2]],
            ],
        )
    )
    assert record.evidence == (("A", 0), ("B", 3))
    assert record.evidence_set_count == 2
    shorter = parse_record(claim("SUPPORTS", [[[1, 1, "A", 0], [1, 2, "B", 3]], [[2, 3, "C", 1]]]))
    assert shorter.evidence == (("C", 1),)


def test_released_wiki_sentence_reconstruction(tmp_path):
    archive = tmp_path / "wiki-pages.zip"
    with zipfile.ZipFile(archive, "w") as wiki:
        wiki.writestr(
            "wiki-pages/wiki-001.jsonl",
            json.dumps({"id": "A", "text": "", "lines": "0\tFirst sentence.\n1\tSecond sentence.\tlink"})
            + "\n"
            + json.dumps({"id": "B", "text": "", "lines": "3\tThird sentence."})
            + "\n",
        )
        wiki.writestr("__MACOSX/._wiki-001.jsonl", b"\x00")
    record = FeverRecord("1", "claim", "REFUTES", (("A", 1), ("B", 3)), 1)
    assert resolve_evidence(archive, [record]) == {("A", 1): "Second sentence.", ("B", 3): "Third sentence."}
    with pytest.raises(ValueError, match="Missing 1 cited"):
        resolve_evidence(archive, [FeverRecord("2", "claim", "REFUTES", (("A", 4),), 1)])


def test_unicode_page_identifier_normalization(tmp_path):
    archive = tmp_path / "wiki-pages.zip"
    with zipfile.ZipFile(archive, "w") as wiki:
        wiki.writestr("wiki-pages/wiki-001.jsonl", json.dumps({"id": "Café", "lines": "4\tSentence."}) + "\n")
    assert resolve_evidence(archive, [FeverRecord("3", "claim", "SUPPORTS", (("Cafe\u0301", 4),), 1)]) == {
        ("Cafe\u0301", 4): "Sentence."
    }


def test_seeded_balanced_sample_and_smoke_preserve_ids(tmp_path):
    records = [
        FeverRecord(str(i + 100 * j), "claim", label, (), 0)
        for j, label in enumerate(LABELS)
        for i in range(120)
    ]
    first = sample(records)
    assert [item.example_id for item in first] == [item.example_id for item in sample(records)]
    assert len(first) == 300
    assert len(chosen_rows(first, True)) == 30
    selected = fixed_sample(records, tmp_path)
    assert [item.example_id for item in selected] == [item.example_id for item in first]
    assert fixed_sample(records, tmp_path) == selected
    (tmp_path / "sample.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Frozen FEVER sample"):
        fixed_sample(records, tmp_path)


def test_gold_evidence_metrics_count_abstention_as_error():
    rows = [
        {"gold_label": "SUPPORTED", "predicted_label": "SUPPORTED"},
        {"gold_label": "SUPPORTED", "predicted_label": "INSUFFICIENT_EVIDENCE"},
        {"gold_label": "CONTRADICTED", "predicted_label": "SUPPORTED"},
        {"gold_label": "CONTRADICTED", "predicted_label": "CONTRADICTED"},
    ]
    result = score(rows, ("SUPPORTED", "CONTRADICTED"))
    assert result["accuracy"] == 0.5
    assert result["per_class"]["SUPPORTED"]["recall"] == 0.5
    assert result["false_support_rate"] == 0.5
    assert result["false_contradiction_rate"] == 0
    assert result["abstention_rate"] == 0.25
    assert result["confusion_matrix"]["SUPPORTED"]["INSUFFICIENT_EVIDENCE"] == 1


def test_three_class_absence_policy_is_explicit():
    rows = [
        {"gold_label": "SUPPORTED", "predicted_label": "CONTRADICTED"},
        {"gold_label": "CONTRADICTED", "predicted_label": "INSUFFICIENT_EVIDENCE"},
        {"gold_label": "INSUFFICIENT_EVIDENCE", "predicted_label": "INSUFFICIENT_EVIDENCE"},
    ]
    result = score(rows, tuple(LABELS.values()))
    assert result["accuracy"] == pytest.approx(1 / 3)
    assert result["per_class"]["INSUFFICIENT_EVIDENCE"]["recall"] == 1
    assert result["gold_evidence_abstention_rate"] == 0.5


def test_separate_cache_identity_and_resume_rows(tmp_path):
    cache = BenchmarkCache(tmp_path / "fever.sqlite3")
    key = cache.key("verifier", "facebook/bart-large-mnli", "binary_entailment", "claim", "evidence")
    assert key != cache.key("verifier", "other", "binary_entailment", "claim", "evidence")
    assert key != cache.key("verifier", "facebook/bart-large-mnli", "three_way_nli", "claim", "evidence")
    cache.put(key, "verifier", {"score": 0.8})
    assert cache.get(key) == {"score": 0.8}
    cache.close()
    path = tmp_path / "predictions.jsonl"
    path.write_text('{"example_id":"17"}\n', encoding="utf-8")
    assert read_jsonl(path) == [{"example_id": "17"}]


def test_frozen_feature_schema_for_fever_inputs():
    assert FEATURE_SCHEMA_VERSION == "scifact-aggregate-v1"
    values = extract_features({"claim": "A claim.", "selected_evidence": []})
    assert tuple(values) == FEATURE_NAMES
    assert values["passage_count"] == 0.0
