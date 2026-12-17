import hashlib
from pathlib import Path

import joblib
import numpy as np
import pytest
import sklearn
from fastapi.testclient import TestClient
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline as ClassifierPipeline
from sklearn.preprocessing import StandardScaler

from app.config import Settings
from app.main import create_app
from app.pipeline import Pipeline
from app.providers import ExtractionDiagnostics
from app.schemas import AtomicClaim, BinaryEntailment, Evidence, Generation, InspectRequest
from app.shadow import CLASSES, TRAINING_MATRIX_SHA256, ShadowVerifier
from benchmarks.learned import FEATURE_NAMES, ConservativeModelA, matrix


def settings(**kwargs):
    return Settings(
        _env_file=None, groq_api_key="", hf_token="", aegis_primary_verifier="huggingface_legacy", **kwargs
    )


@pytest.fixture
def trusted_file(tmp_path, monkeypatch):
    # Synthetic test coefficients; the frozen project weights are never changed or retrained.
    size = len(FEATURE_NAMES)
    scale = StandardScaler()
    scale.mean_, scale.scale_, scale.var_ = np.zeros(size), np.ones(size), np.ones(size)
    scale.n_features_in_, scale.n_samples_seen_ = size, 1
    estimator = LogisticRegression()
    estimator.classes_ = np.asarray(sorted(CLASSES))
    estimator.coef_, estimator.intercept_ = np.zeros((3, size)), np.log([0.8, 0.1, 0.1])
    estimator.n_features_in_, estimator.n_iter_ = size, np.asarray([1])
    model = ConservativeModelA(ClassifierPipeline([("scale", scale), ("model", estimator)]), 0.70)
    metadata = {
        "model_type": "multiclass logistic regression with contradiction abstention",
        "classifier_version": "scifact-model-a-final-v1",
        "feature_schema_version": "scifact-aggregate-v1",
        "feature_order": list(FEATURE_NAMES),
        "class_mapping": list(CLASSES),
        "estimator_class_order": sorted(CLASSES),
        "training_feature_matrix_sha256": TRAINING_MATRIX_SHA256,
        "contradiction_threshold": 0.70,
        "score_is_calibrated": False,
        "scikit_learn_version": sklearn.__version__,
    }
    path = tmp_path / "trusted.joblib"

    def save():
        joblib.dump({"model": model, "metadata": metadata}, path)
        monkeypatch.setattr(
            "app.shadow.TRUSTED_ARTIFACT_SHA256", hashlib.sha256(path.read_bytes()).hexdigest()
        )

    save()
    return path, model, metadata, save


def compatible_evidence():
    return [
        Evidence(
            source_name="Wikipedia",
            title="Tower",
            snippet="The Eiffel Tower opened in 1889.",
            ranking_method="embedding",
            retrieval_score=0.9,
            evidence_support_score=0.95,
            verification_mode="binary_entailment",
        )
    ]


def configured_shadow(trusted_file):
    path, *_ = trusted_file
    return ShadowVerifier(settings(aegis_learned_verifier_mode="shadow", aegis_learned_model_path=str(path)))


def test_frozen_project_artifact_loads_when_available():
    path = (
        Path(__file__).resolve().parents[1] / "benchmark_results/scifact_final_verifier/model_a_frozen.joblib"
    )
    if not path.is_file():
        pytest.skip("Frozen research artifact is mounted separately from source control")
    shadow = ShadowVerifier(settings(aegis_learned_verifier_mode="shadow"))
    assert shadow.status == "ready"
    assert shadow.metadata["contradiction_threshold"] == 0.70
    assert shadow.metadata["score_is_calibrated"] is False
    assert shadow.artifact_bytes == 3469


def test_model_loading_and_frozen_feature_order(trusted_file, monkeypatch):
    shadow = configured_shadow(trusted_file)
    assert shadow.status == "ready"
    observed = []
    original = shadow.model.classifier.predict

    def capture(x):
        observed.append(x.copy())
        return original(x)

    monkeypatch.setattr(shadow.model.classifier, "predict", capture)
    evidence = compatible_evidence()
    result = shadow.observe("The Eiffel Tower opened in 1889.", "SUPPORTED", evidence, "binary_entailment")
    expected = matrix(
        [
            {
                "claim": "The Eiffel Tower opened in 1889.",
                "selected_evidence": [item.model_dump(mode="json") for item in evidence],
                "deterministic_conflict": False,
            }
        ]
    )
    np.testing.assert_array_equal(observed[0], expected)
    assert result.status == "CONTRADICTED" and result.agree is False
    assert result.feature_latency_ms > 0 and result.inference_latency_ms > 0
    assert result.total_latency_ms >= result.inference_latency_ms


@pytest.mark.parametrize(
    "score,expected,abstained", [(0.699, "INSUFFICIENT_EVIDENCE", True), (0.701, "CONTRADICTED", False)]
)
def test_frozen_threshold_and_abstention(trusted_file, score, expected, abstained):
    shadow = configured_shadow(trusted_file)
    shadow.model.classifier.named_steps["model"].intercept_ = np.log(
        [score, (1 - score) / 2, (1 - score) / 2]
    )
    result = shadow.observe(
        "The Eiffel Tower opened in 1889.", "SUPPORTED", compatible_evidence(), "binary_entailment"
    )
    assert result.raw_class == "CONTRADICTED"
    assert result.status == expected and result.abstained is abstained
    assert result.threshold == 0.70 and result.score_is_calibrated is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("feature_schema_version", "unsupported"),
        ("feature_order", list(reversed(FEATURE_NAMES))),
        ("class_mapping", ["SUPPORTED"]),
        ("estimator_class_order", list(CLASSES)),
        ("model_type", "other"),
        ("contradiction_threshold", 0.6),
        ("scikit_learn_version", "0.0"),
        ("training_feature_matrix_sha256", "unknown"),
        ("score_is_calibrated", True),
    ],
)
async def test_incompatible_metadata_degrades_without_changing_rules(trusted_file, field, value):
    _path, _model, metadata, save = trusted_file
    metadata[field] = value
    save()
    shadow = configured_shadow(trusted_file)
    assert shadow.status == "degraded"
    result = await Pipeline(FakeModels(), FakeRetriever(), settings(), shadow_verifier=shadow).inspect(
        InspectRequest(prompt="When did the Eiffel Tower open?"), "metadata-test"
    )
    assert result.verdict == "PASS"
    assert result.telemetry.learned_verifier_status == "degraded"
    assert result.claims[0].shadow.status is None


@pytest.mark.parametrize("kind", ["missing", "corrupt"])
async def test_unavailable_artifact_keeps_fastapi_working(tmp_path, kind):
    path = tmp_path / "model.joblib"
    if kind == "corrupt":
        path.write_bytes(b"corrupt")
    config = settings(aegis_learned_verifier_mode="shadow", aegis_learned_model_path=str(path))
    pipeline = Pipeline(FakeModels(), FakeRetriever(), config)
    with TestClient(create_app(config, pipeline)) as client:
        response = client.post("/api/guardrail/inspect", json={"prompt": "When did the Eiffel Tower open?"})
        assert response.status_code == 200
        assert response.json()["verdict"] == "PASS"
        assert response.json()["telemetry"]["shadow_model_status"] == "degraded"


def test_disabled_mode_does_not_load_model(trusted_file, monkeypatch):
    monkeypatch.setattr(
        "benchmarks.learned.load_model", lambda *_: pytest.fail("Disabled mode loaded an artifact")
    )
    shadow = ShadowVerifier(settings())
    assert shadow.status == "disabled"
    assert shadow.observe("claim", "SUPPORTED", compatible_evidence(), "binary_entailment") is None


def test_cloudflare_embeddings_are_not_sent_to_frozen_shadow(trusted_file):
    path, *_ = trusted_file
    shadow = ShadowVerifier(
        settings(
            aegis_learned_verifier_mode="shadow",
            aegis_learned_model_path=str(path),
            aegis_embedding_provider="cloudflare",
        )
    )
    result = shadow.observe("claim", "SUPPORTED", compatible_evidence(), "binary_entailment")
    assert result.status is None and result.model_status == "degraded"
    assert result.error_code == "incompatible_embedding_provider"


@pytest.mark.parametrize("missing", ["evidence", "bart", "embedding", "three_way", "context"])
def test_missing_or_incompatible_features_do_not_create_predictions(trusted_file, missing):
    shadow = configured_shadow(trusted_file)
    evidence = compatible_evidence()
    mode = "binary_entailment"
    if missing == "evidence":
        evidence = []
    elif missing == "bart":
        evidence[0].evidence_support_score = None
    elif missing == "embedding":
        evidence[0].ranking_method = "lexical"
    elif missing == "context":
        evidence[0].independent = False
    else:
        mode = "three_way_nli"
    result = shadow.observe("claim", "SUPPORTED", evidence, mode)
    assert result.model_status == "degraded" and result.status is None and result.agree is None


class FakeModels:
    verification_mode = "binary_entailment"

    def __init__(self, kind="supported"):
        self.kind = kind
        self.calls = {"generate": 0, "embed": 0, "verify": 0}

    async def generate(self, _prompt):
        self.calls["generate"] += 1
        answer = f"The Eiffel Tower opened in {1989 if self.kind == 'contradicted' else 1889}."
        return Generation(
            answer=answer,
            claims=[
                AtomicClaim(
                    text=answer,
                    verifiable=True,
                    claim_type="factual",
                    source_sentence_index=None,
                    source_quote=None,
                    contextualized=False,
                )
            ],
        ), ExtractionDiagnostics()

    async def embed(self, texts):
        self.calls["embed"] += 1
        return np.tile([1.0, 0.0], (len(texts), 1))

    async def verify(self, _premise, _hypothesis):
        self.calls["verify"] += 1
        return BinaryEntailment(evidence_support_score=0.95 if self.kind == "supported" else 0.1)


class FakeRetriever:
    async def retrieve(self, _claim):
        item = compatible_evidence()[0]
        item.ranking_method = "lexical"
        item.evidence_support_score = None
        return [item]


@pytest.mark.parametrize(
    "rule,shadow_class,verdict",
    [
        ("supported", "SUPPORTED", "PASS"),
        ("contradicted", "CONTRADICTED", "BLOCK"),
        ("supported", "CONTRADICTED", "PASS"),
        ("contradicted", "SUPPORTED", "BLOCK"),
        ("insufficient", "SUPPORTED", "REVIEW"),
        ("insufficient", "CONTRADICTED", "REVIEW"),
        ("insufficient", "INSUFFICIENT_EVIDENCE", "REVIEW"),
    ],
)
async def test_complete_pipeline_preserves_rule_authority(trusted_file, rule, shadow_class, verdict, caplog):
    shadow = configured_shadow(trusted_file)
    logits = np.full(3, 0.1)
    logits[list(shadow.model.classifier.classes_).index(shadow_class)] = 0.8
    shadow.model.classifier.named_steps["model"].intercept_ = np.log(logits)
    off_models, on_models = FakeModels(rule), FakeModels(rule)
    request = InspectRequest(prompt="When did the Eiffel Tower open?")
    baseline = await Pipeline(off_models, FakeRetriever(), settings()).inspect(request, "off")
    with caplog.at_level("INFO", logger="aegis"):
        observed = await Pipeline(on_models, FakeRetriever(), settings(), shadow_verifier=shadow).inspect(
            request, "on"
        )
    assert observed.verdict == baseline.verdict == verdict
    assert observed.risk_score == baseline.risk_score
    assert observed.summary == baseline.summary and observed.decision_reasons == baseline.decision_reasons
    assert observed.claims[0].status == baseline.claims[0].status
    assert observed.verdict_authority == "rules"
    assert observed.claims[0].shadow.status == shadow_class
    assert off_models.calls == on_models.calls == {"generate": 1, "embed": 1, "verify": 1}
    agrees = observed.claims[0].status == shadow_class
    assert observed.telemetry.shadow_agreements == int(agrees)
    assert observed.telemetry.shadow_disagreements == int(not agrees)
    assert observed.telemetry.shadow_claims_evaluated == 1
    assert observed.telemetry.shadow_agreement_rate == float(agrees)
    assert observed.telemetry.shadow_inference_latency_ms > 0
    assert observed.telemetry.shadow_total_latency_ms >= observed.telemetry.shadow_inference_latency_ms
    assert "learned_shadow" in caplog.text and request.prompt not in caplog.text


async def test_shadow_prediction_failure_never_adds_a_production_provider_failure(trusted_file, monkeypatch):
    shadow = configured_shadow(trusted_file)
    monkeypatch.setattr(shadow.model, "predict", lambda *_: (_ for _ in ()).throw(RuntimeError("broken")))
    result = await Pipeline(FakeModels(), FakeRetriever(), settings(), shadow_verifier=shadow).inspect(
        InspectRequest(prompt="When did the Eiffel Tower open?"), "failure"
    )
    assert result.verdict == "PASS" and result.telemetry.provider_failures == []
    assert result.claims[0].shadow.error_code == "shadow_inference_failed"
