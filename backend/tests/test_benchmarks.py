import json
from types import SimpleNamespace

import numpy as np
import pytest

from app.providers import ProviderError
from app.schemas import Evidence
from benchmarks.cache import BenchmarkCache
from benchmarks.metrics import classification
from benchmarks.runner import (
    Evaluator,
    pending_records,
    read_jsonl,
    retryable_provider_errors,
    successful_rows,
)
from benchmarks.scifact import SciFactRecord, load, map_label, stratified_sample


def record(number, label):
    return SciFactRecord(str(number), f"claim {number}", label, (), ())


def test_label_mapping_and_stratified_seed():
    assert map_label("SUPPORT") == "SUPPORTED"
    assert map_label("CONTRADICT") == "CONTRADICTED"
    assert map_label("NOINFO") == "INSUFFICIENT_EVIDENCE"
    with pytest.raises(ValueError, match="Unknown SciFact label"):
        map_label("REFUTES")
    records = [record(i, label) for label in ("SUPPORT", "CONTRADICT", "NOINFO") for i in range(10)]
    first = stratified_sample(records, 15, 42, ("SUPPORT", "CONTRADICT", "NOINFO"))
    second = stratified_sample(records, 15, 42, ("SUPPORT", "CONTRADICT", "NOINFO"))
    assert [item.example_id for item in first] == [item.example_id for item in second]
    assert {
        label: sum(item.label == label for item in first) for label in ("SUPPORT", "CONTRADICT", "NOINFO")
    } == {
        "SUPPORT": 5,
        "CONTRADICT": 5,
        "NOINFO": 5,
    }
    assert len(stratified_sample(records, 100, 42, ("SUPPORT", "CONTRADICT", "NOINFO"))) == 30


def test_record_parsing_and_malformed_record(tmp_path):
    (tmp_path / "corpus.jsonl").write_text(
        json.dumps({"doc_id": 1, "title": "Paper", "abstract": ["Evidence."], "structured": False}) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "claims_dev.jsonl").write_text(
        json.dumps(
            {
                "id": 7,
                "claim": "Claim.",
                "evidence": {"1": [{"label": "SUPPORT", "sentences": [0]}]},
                "cited_doc_ids": [1],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    parsed = load(tmp_path)
    assert parsed[0].rationale_sentences == ("Evidence.",)
    (tmp_path / "claims_dev.jsonl").write_text("not-json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed JSONL"):
        load(tmp_path)


def test_metrics_confusion_and_guardrail_rates():
    rows = [
        {"gold_label": "SUPPORTED", "predicted_label": "SUPPORTED"},
        {"gold_label": "CONTRADICTED", "predicted_label": "INSUFFICIENT_EVIDENCE"},
        {"gold_label": "INSUFFICIENT_EVIDENCE", "predicted_label": "CONTRADICTED"},
        {"gold_label": "CONTRADICTED", "predicted_label": "SUPPORTED"},
    ]
    result = classification(rows)
    assert result["accuracy"] == 0.25
    assert result["confusion_matrix"]["CONTRADICTED"]["SUPPORTED"] == 1
    assert result["false_contradiction_rate"] == 0.5
    assert result["false_support_rate"] == pytest.approx(1 / 3)
    assert result["contradiction_recall"] == 0


def test_cache_and_resume_malformed_handling(tmp_path):
    cache = BenchmarkCache(tmp_path / "cache.sqlite3")
    key = cache.key("verifier", "model", "mode", "claim", "evidence")
    assert cache.get(key) is None
    cache.put(key, "verifier", {"score": 0.5})
    assert cache.get(key) == {"score": 0.5}
    cache.close()
    path = tmp_path / "predictions.jsonl"
    path.write_text('{"example_id":"1"}\n', encoding="utf-8")
    assert read_jsonl(path)[0]["example_id"] == "1"
    assert [
        item.example_id
        for item in pending_records([record(1, "SUPPORT"), record(2, "SUPPORT")], read_jsonl(path))
    ] == ["2"]
    path.write_text("{bad\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed resume file"):
        read_jsonl(path)


def test_failed_resume_rows_remain_pending():
    selected = [record(1, "SUPPORT"), record(2, "SUPPORT")]
    existing = successful_rows([{"example_id": "1", "provider_errors": ["timeout"]}, {"example_id": "2"}])
    assert [item.example_id for item in pending_records(selected, existing)] == ["1"]
    assert retryable_provider_errors(["huggingface_nli: timeout"])
    assert not retryable_provider_errors(["huggingface_nli: http_402"])


async def test_quota_failure_stops_before_verifier_calls(tmp_path):
    class QuotaModels:
        verification_mode = "binary_entailment"
        verifier_calls = 0

        async def embed(self, _texts):
            raise ProviderError("huggingface_embeddings", "http_402", retry_after_seconds=120)

        async def verify(self, _premise, _hypothesis):
            self.verifier_calls += 1

    models = QuotaModels()
    cache = BenchmarkCache(tmp_path / "cache.sqlite3")
    evaluator = Evaluator(
        models,
        SimpleNamespace(hf_embedding_model="bge", hf_nli_model="bart", max_evidence_per_claim=3),
        cache,
        "full_context",
    )
    result = await evaluator.evaluate(
        SimpleNamespace(
            example_id="1",
            claim="A factual claim.",
            label="NOINFO",
            documents=({"title": "Paper", "doc_id": 1, "abstract": ["A factual claim has evidence."]},),
        )
    )
    assert result["provider_errors"] == ["huggingface_embeddings: http_402"]
    assert models.verifier_calls == 0
    assert evaluator.stats["embedding_requests"] == 1
    assert evaluator.stats["verifier_requests"] == 0
    assert evaluator.quota_events[0]["retry_after_seconds"] == 120
    cache.close()


async def test_rate_limit_stops_after_first_verifier_request(tmp_path, monkeypatch):
    class RateLimitedModels:
        verification_mode = "binary_entailment"
        verifier_calls = 0

        async def embed(self, texts):
            return np.tile([1.0, 0.0], (len(texts), 1))

        async def verify(self, _premise, _hypothesis):
            self.verifier_calls += 1
            raise ProviderError(
                "huggingface_nli",
                "rate_limited",
                429,
                retry_after_seconds=45,
                rate_limit_metadata={"retry-after": "45"},
            )

    monkeypatch.setattr(
        "benchmarks.runner.candidates",
        lambda *_: [
            Evidence(source_name="SciFact", title="Paper", snippet=f"Evidence {number}.") for number in (1, 2)
        ],
    )
    models = RateLimitedModels()
    cache = BenchmarkCache(tmp_path / "cache.sqlite3")
    evaluator = Evaluator(
        models,
        SimpleNamespace(hf_embedding_model="bge", hf_nli_model="bart", max_evidence_per_claim=2),
        cache,
        "full_context",
    )
    result = await evaluator.evaluate(SimpleNamespace(example_id="2", claim="A claim."))
    assert result["provider_errors"] == ["huggingface_nli: rate_limited"]
    assert models.verifier_calls == 1
    assert evaluator.stats["embedding_requests"] == 1
    assert evaluator.stats["verifier_requests"] == 1
    assert evaluator.quota_events[0]["rate_limit_metadata"] == {"retry-after": "45"}
    cache.close()
