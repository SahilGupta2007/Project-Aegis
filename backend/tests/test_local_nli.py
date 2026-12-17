import asyncio
import hashlib
import json
import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

from app import local_nli
from app.config import Settings
from app.local_nli import LocalNLI, LocalNLIError, normalize_logits, validate_artifacts
from benchmarks.local_nli import Policy, aggregate, metrics, select_policy
from scripts.run_local_nli_experiment import frozen_json, validate_source


def signal(label):
    return normalize_logits(np.asarray([[8 if c == label else -8 for c in local_nli.LABELS]]), 1)[0]


@pytest.fixture
def fake_model(monkeypatch):
    model = LocalNLI()
    seen = {}

    def encode(pairs):
        seen["pairs"] = pairs
        return [
            SimpleNamespace(ids=[1, 11, 2, 12, 2][: 4 + i], attention_mask=[1] * (4 + i))
            for i in range(len(pairs))
        ]

    def run(names, inputs):
        seen["inputs"] = inputs
        return [np.asarray([[0, 10, 0]] * len(inputs["input_ids"]), dtype=np.float32)]

    model.tokenizer = SimpleNamespace(encode_batch=encode)
    model.session = SimpleNamespace(run=run)
    monkeypatch.setattr(model, "load", lambda: None)
    yield model, seen
    model.close()


def test_pair_order_padding_batch_and_label_mapping(fake_model):
    model, seen = fake_model
    rows = model.predict([("evidence", "claim"), ("evidence 2", "claim 2")])
    assert seen["pairs"] == [("evidence", "claim"), ("evidence 2", "claim 2")]
    assert seen["inputs"]["input_ids"].dtype == np.int64
    assert seen["inputs"]["input_ids"].shape == (2, 5)
    assert seen["inputs"]["attention_mask"].tolist() == [[1, 1, 1, 1, 0], [1, 1, 1, 1, 1]]
    assert all(row["predicted_nli_class"] == "SUPPORTED" and not row["score_is_calibrated"] for row in rows)


@pytest.mark.parametrize("label", local_nli.LABELS)
def test_three_way_scores_have_explicit_meaning(label):
    row = signal(label)
    assert row["predicted_nli_class"] == label
    assert sum(row[k] for k in ("entailment_score", "contradiction_score", "neutral_score")) == pytest.approx(
        1
    )


@pytest.mark.parametrize(
    "bad", [np.zeros((1, 2)), np.zeros((2, 3)), [[np.nan, 0, 1]], [[0, np.inf, 1]], [["a", "b", "c"]]]
)
def test_invalid_logits(bad):
    with pytest.raises(LocalNLIError, match="invalid_logits"):
        normalize_logits(bad, 1)


def test_no_truncation(fake_model):
    model, _ = fake_model
    model.max_length = 3
    with pytest.raises(LocalNLIError, match="input_too_long"):
        model.predict([("full evidence", "full claim")])


@pytest.mark.parametrize("pairs", [[], [("", "claim")], [("evidence", "claim")] * 5])
def test_input_bounds(pairs):
    model = LocalNLI()
    try:
        with pytest.raises(LocalNLIError, match="input_bounds"):
            model.predict(pairs)
    finally:
        model.close()


def test_missing_and_corrupt_artifacts(tmp_path, monkeypatch):
    monkeypatch.setattr(local_nli, "MANIFEST", {"files": {"model.onnx": {"size": 2, "sha256": "bad"}}})
    with pytest.raises(LocalNLIError, match="model_missing"):
        validate_artifacts(tmp_path)
    (tmp_path / "model.onnx").write_bytes(b"xx")
    with pytest.raises(LocalNLIError, match="artifact_integrity_failed"):
        validate_artifacts(tmp_path)


def test_label_configuration_mismatch(tmp_path, monkeypatch):
    monkeypatch.setattr(
        local_nli, "MANIFEST", {"files": {}, "labels": ["contradiction", "entailment", "neutral"]}
    )
    (tmp_path / "config.json").write_text(json.dumps({"id2label": {"0": "entailment"}}))
    (tmp_path / "tokenizer_config.json").write_text("{}")
    with pytest.raises(LocalNLIError, match="model_metadata_mismatch"):
        validate_artifacts(tmp_path)


async def test_timeout_keeps_worker_slot_until_native_work_finishes(monkeypatch):
    model = LocalNLI()
    monkeypatch.setattr(model, "predict", lambda _: (time.sleep(0.1), [signal("SUPPORTED")])[1])
    try:
        with pytest.raises(LocalNLIError, match="inference_timeout"):
            await model.predict_async([("p", "h")], timeout=0.01)
        with pytest.raises(LocalNLIError, match="inference_busy"):
            await model.predict_async([("p", "h")], queue_timeout=0.01)
        await asyncio.sleep(0.12)
        assert (await model.predict_async([("p", "h")]))[0]["predicted_nli_class"] == "SUPPORTED"
    finally:
        model.close()


def test_conflict_relevance_neutral_and_absence_policy():
    p = Policy(0.8, 0.9, 0.3)
    supported = {"snippet": "The trial increased accuracy.", "local_nli": signal("SUPPORTED")}
    contradicted = {"snippet": "The trial decreased accuracy.", "local_nli": signal("CONTRADICTED")}
    assert (
        aggregate("The trial increased accuracy.", [supported, contradicted], p)[0] == "INSUFFICIENT_EVIDENCE"
    )
    assert (
        aggregate(
            "The trial increased accuracy.", [{**contradicted, "snippet": "Unrelated flowers bloom."}], p
        )[0]
        == "INSUFFICIENT_EVIDENCE"
    )
    assert aggregate("claim", [], p)[0] == "INSUFFICIENT_EVIDENCE"
    assert (
        aggregate("claim", [{"snippet": "claim", "local_nli": signal("INSUFFICIENT_EVIDENCE")}], p)[0]
        == "INSUFFICIENT_EVIDENCE"
    )


def test_failed_or_nonindependent_evidence_cannot_decide():
    e = {"snippet": "claim", "local_nli": signal("CONTRADICTED")}
    for bad in ({**e, "error": "input_too_long"}, {**e, "independent": False}):
        assert aggregate("claim", [bad], Policy(0.6, 0.7, 0))[0] == "INSUFFICIENT_EVIDENCE"


def test_metrics_and_deterministic_selection():
    rows = [
        {
            "example_id": str(i),
            "claim": "claim",
            "gold_label": label,
            "evidence": [{"snippet": "claim", "local_nli": signal(label)}],
        }
        for i, label in enumerate(local_nli.LABELS)
    ]
    assert metrics(rows, None)["accuracy"] == 1
    assert metrics(rows[:2], None, ("SUPPORTED", "CONTRADICTED"))["macro_f1"] == 1
    assert select_policy(rows)[0] == select_policy(rows)[0]


def test_resume_metadata_preserved(tmp_path):
    path = tmp_path / "metadata.json"
    frozen_json(path, {"model": "pinned", "sample": [1, 2]})
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    frozen_json(path, {"model": "pinned", "sample": [1, 2]})
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    with pytest.raises(ValueError, match="Frozen"):
        frozen_json(path, {"model": "different"})


def test_dataset_does_not_silently_change():
    with pytest.raises(ValueError, match="Source count"):
        validate_source("fever", [])


def test_memory_pressure_prevents_session_creation(monkeypatch, tmp_path):
    monkeypatch.setattr(local_nli, "validate_artifacts", lambda _: None)
    monkeypatch.setattr(local_nli, "memory_bytes", lambda: {"rss": 900_000_000})
    model = LocalNLI(tmp_path)
    try:
        with pytest.raises(LocalNLIError, match="memory_pressure"):
            model.load()
        assert model.session is None
    finally:
        model.close()


def test_unsupported_cpu_is_explicit(monkeypatch, tmp_path):
    monkeypatch.setattr(local_nli, "validate_artifacts", lambda _: None)
    monkeypatch.setitem(np._core._multiarray_umath.__cpu_features__, "AVX2", False)
    model = LocalNLI(tmp_path)
    try:
        with pytest.raises(LocalNLIError, match="unsupported_cpu"):
            model.load()
    finally:
        model.close()


def test_resource_configuration_is_bounded(monkeypatch):
    assert not Settings(_env_file=None).aegis_local_nli_enabled
    monkeypatch.setenv("AEGIS_LOCAL_NLI_MAX_CONCURRENCY", "1")
    assert Settings(_env_file=None).aegis_local_nli_max_concurrency == 1
    for options in (
        {"aegis_local_nli_max_length": 513},
        {"aegis_local_nli_max_concurrency": 2},
        {"aegis_local_nli_cpu_threads": 20},
    ):
        with pytest.raises(ValueError):
            Settings(_env_file=None, **options)


async def test_experiment_failure_is_review_compatible(monkeypatch):
    from app.local_nli_experiment import ExperimentalNLIRequest, LocalNLIExperiment

    experiment = LocalNLIExperiment(Settings(_env_file=None))

    async def fail(*args):
        raise LocalNLIError("inference_timeout")

    monkeypatch.setattr(experiment.model, "predict_async", fail)
    try:
        result = await experiment.evaluate(
            ExperimentalNLIRequest(
                claim="claim", evidence=[{"text": "evidence", "source": "test", "independent": True}]
            )
        )
        assert result["experimental_status"] == "INSUFFICIENT_EVIDENCE"
        assert result["review_required"] and not result["production_decision_authority"]
        assert result["provider_status"] == "degraded"
        assert "local_nli" not in result["evidence"][0]
    finally:
        experiment.model.close()


@pytest.mark.parametrize("enabled,environment", [(False, "development"), (True, "production")])
def test_endpoint_disabled_by_default_and_for_production(enabled, environment):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(
        create_app(Settings(_env_file=None, aegis_local_nli_enabled=enabled, backend_env=environment))
    ) as client:
        assert (
            client.post("/api/experimental/local-nli", json={"claim": "claim", "evidence": []}).status_code
            == 404
        )


def test_experimental_endpoint_reuses_one_session_and_no_remote_calls(monkeypatch):
    import httpx
    from fastapi.testclient import TestClient

    from app.main import create_app

    async def forbidden(*args, **kwargs):
        raise AssertionError("Experimental endpoint must not issue remote requests")

    monkeypatch.setattr(httpx.AsyncClient, "send", forbidden)
    with TestClient(
        create_app(Settings(_env_file=None, aegis_local_nli_enabled=True)),
        base_url="http://localhost",
        client=("127.0.0.1", 50000),
    ) as client:
        model = client.app.state.local_nli_experiment.model

        async def mock_predict(pairs, *args):
            assert pairs == [("Evidence says claim.", "claim")]
            return [signal("SUPPORTED")]

        monkeypatch.setattr(model, "predict_async", mock_predict)
        for _ in range(2):
            response = client.post(
                "/api/experimental/local-nli",
                json={
                    "claim": "claim",
                    "evidence": [{"text": "Evidence says claim.", "source": "test", "independent": True}],
                },
            )
            assert response.status_code == 200
            assert response.json()["experimental_status"] == "SUPPORTED"
            assert response.json()["production_decision_authority"] is False
            assert client.app.state.local_nli_experiment.model is model


def test_direct_local_nli_endpoint_rejects_remote_clients_and_hosts():
    from fastapi.testclient import TestClient

    from app.main import create_app

    settings = Settings(_env_file=None, aegis_local_nli_enabled=True)
    for address, base_url in [
        (("203.0.113.8", 50000), "http://localhost"),
        (("127.0.0.1", 50000), "http://example.com"),
    ]:
        with TestClient(create_app(settings), base_url=base_url, client=address) as client:
            response = client.post("/api/experimental/local-nli", json={"claim": "claim", "evidence": []})
            assert response.status_code == 404


def test_runtime_policy_matches_frozen_pre_fever_selection():
    from app.local_nli_policy import EXPERIMENTAL_POLICY

    assert EXPERIMENTAL_POLICY == Policy(0.6, 0.98, 0.3)


@pytest.mark.parametrize("wrong", [None, "inputs", "output"])
def test_mock_onnx_session_contract_and_single_load(monkeypatch, tmp_path, wrong):
    calls = []
    inputs = [
        SimpleNamespace(name=name, type="tensor(int64)", shape=["batch", "sequence"])
        for name in ("input_ids", "attention_mask")
    ]
    outputs = [SimpleNamespace(name="logits", type="tensor(float)", shape=["batch", 3])]
    if wrong == "inputs":
        inputs[0].type = "tensor(float)"
    if wrong == "output":
        outputs[0].shape[-1] = 2

    def make_session(path, options, providers):
        calls.append((path, options, providers))
        return SimpleNamespace(get_inputs=lambda: inputs, get_outputs=lambda: outputs)

    fake_ort = SimpleNamespace(
        SessionOptions=lambda: SimpleNamespace(add_session_config_entry=lambda *args: None),
        ExecutionMode=SimpleNamespace(ORT_SEQUENTIAL=0),
        InferenceSession=make_session,
    )
    fake_tokenizer = SimpleNamespace(
        no_truncation=lambda: None,
        no_padding=lambda: None,
        token_to_id=lambda name: {"[PAD]": 0, "[CLS]": 1}[name],
    )
    monkeypatch.setitem(sys.modules, "onnxruntime", fake_ort)
    monkeypatch.setitem(
        sys.modules,
        "tokenizers",
        SimpleNamespace(Tokenizer=SimpleNamespace(from_file=lambda _: fake_tokenizer)),
    )
    monkeypatch.setattr(local_nli, "validate_artifacts", lambda _: None)
    monkeypatch.setattr(local_nli, "memory_bytes", lambda: {"rss": 100_000_000})
    monkeypatch.setitem(np._core._multiarray_umath.__cpu_features__, "AVX2", True)
    model = LocalNLI(tmp_path)
    try:
        if wrong:
            with pytest.raises(LocalNLIError, match="onnx_.*_mismatch"):
                model.load()
        else:
            model.load()
            model.load()
            assert len(calls) == 1 and calls[0][2] == ["CPUExecutionProvider"]
            assert calls[0][1].intra_op_num_threads == 2
            assert not calls[0][1].enable_cpu_mem_arena
    finally:
        model.close()


async def test_optional_local_diagnostic_cannot_change_normal_pipeline(monkeypatch):
    from test_shadow import FakeModels, FakeRetriever

    from app.pipeline import Pipeline
    from app.schemas import InspectRequest

    monkeypatch.setattr(LocalNLI, "load", lambda _: pytest.fail("Normal pipeline loaded local NLI"))
    legacy = Settings(_env_file=None, aegis_primary_verifier="huggingface_legacy")
    for kind in ("supported", "contradicted", "insufficient"):
        request = InspectRequest(prompt="When did the Eiffel Tower open?")
        off = await Pipeline(FakeModels(kind), FakeRetriever(), legacy).inspect(request, "same")
        on = await Pipeline(
            FakeModels(kind), FakeRetriever(), legacy.model_copy(update={"aegis_local_nli_enabled": True})
        ).inspect(request, "same")
        assert on.verdict == off.verdict
        assert on.claims == off.claims and on.summary == off.summary


def test_partial_failure_cannot_be_hidden_by_a_decisive_pair():
    evidence = [
        {"snippet": "claim", "local_nli": signal("CONTRADICTED")},
        {"snippet": "long passage", "error": "input_too_long_no_truncation"},
    ]
    assert aggregate("claim", evidence, Policy(0.6, 0.98, 0.3)) == (
        "INSUFFICIENT_EVIDENCE",
        "incomplete_inference",
    )


def test_backend_starts_without_optional_runtime_dependencies(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    monkeypatch.setitem(sys.modules, "tokenizers", None)
    with TestClient(create_app(Settings(_env_file=None))) as client:
        assert client.get("/api/health").status_code == 200


def test_explicit_loading_reports_missing_optional_dependencies(monkeypatch):
    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    monkeypatch.setattr(local_nli, "validate_artifacts", lambda _: None)
    monkeypatch.setattr(local_nli, "memory_bytes", lambda: {"rss": 100_000_000})
    monkeypatch.setitem(np._core._multiarray_umath.__cpu_features__, "AVX2", True)
    model = LocalNLI()
    try:
        with pytest.raises(LocalNLIError, match="optional_dependency_unavailable"):
            model.load()
    finally:
        model.close()


def test_pinned_download_verifies_bytes_and_reuses_cache(tmp_path, monkeypatch):
    import httpx

    from scripts import download_local_nli

    content = b"trusted fixture"
    spec = {"size": len(content), "sha256": hashlib.sha256(content).hexdigest()}
    monkeypatch.setattr(
        download_local_nli,
        "MANIFEST",
        {"model_id": "trusted/model", "revision": "a" * 40, "files": {"model.onnx": spec}},
    )
    monkeypatch.setattr(download_local_nli, "validate_artifacts", lambda _: None)
    calls = []

    def send(request):
        calls.append(request)
        assert request.url.host == "huggingface.co"
        assert "a" * 40 in request.url.path
        assert "authorization" not in request.headers
        return httpx.Response(200, content=content)

    client_factory = httpx.Client
    monkeypatch.setattr(
        download_local_nli.httpx, "Client", lambda **_: client_factory(transport=httpx.MockTransport(send))
    )
    download_local_nli.download(tmp_path)
    download_local_nli.download(tmp_path)
    assert (tmp_path / "model.onnx").read_bytes() == content
    assert len(calls) == 1
