import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.local_nli import LocalNLI, LocalNLIError
from app.local_nli_verifier import local_claim_result
from app.main import create_app
from app.pipeline import Pipeline
from app.providers import ProviderError
from app.schemas import NLI, Evidence
from app.verifier import response_verdict
from tests.test_pipeline import FakeModels, FakeRetriever


class LocalOnlyModels(FakeModels):
    async def verify(self, premise, hypothesis):
        pytest.fail("Primary local verification called the hosted verifier")

    async def embed(self, texts):
        if self.fail:
            raise ProviderError("cloudflare_embeddings", "connection_failed")
        return await super().embed(texts)


@pytest.mark.parametrize(
    "scores,threshold,embedding_failed,expected",
    [
        ((0.60, 0.02, 0.38), 0.75, False, "PASS"),
        ((0.01, 0.98, 0.01), 0.75, False, "BLOCK"),
        ((0.01, 0.97, 0.02), 0.01, False, "REVIEW"),
        ((0.01, 0.98, 0.01), 0.99, False, "REVIEW"),
        ((0.20, 0.05, 0.75), 0.75, False, "REVIEW"),
        ((0.60, 0.02, 0.38), 0.75, True, "PASS"),
        ((0.20, 0.05, 0.75), 0.75, True, "REVIEW"),
        (None, 0.75, True, "REVIEW"),
    ],
)
def test_default_verifier_and_lexical_recovery(monkeypatch, scores, threshold, embedding_failed, expected):
    async def predict(self, pairs, timeout):
        assert pairs == [("The Eiffel Tower opened in 1889.", "The Eiffel Tower opened in 1889.")]
        if scores is None:
            raise LocalNLIError("model_missing")
        return [dict(zip(("entailment_score", "contradiction_score", "neutral_score"), scores, strict=True))]

    monkeypatch.setattr(LocalNLI, "predict_async", predict)
    config = Settings(_env_file=None, aegis_embedding_provider="cloudflare")
    with TestClient(
        create_app(config, Pipeline(LocalOnlyModels(fail=embedding_failed), FakeRetriever(), config))
    ) as client:
        health = client.get("/api/health").json()
        assert health["verifier_provider"] == "local_onnx"
        assert health["embedding_fallback"] == "lexical"
        assert "huggingface_nli" not in health["providers"]
        response = client.post("/api/guardrail/inspect", json={"prompt": "Tower", "threshold": threshold})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["verdict"] == expected
    assert body["verdict_authority"] == "rules"
    trace = body["telemetry"]
    assert trace["verifier_provider"] == "local_onnx"
    assert trace["retrieval_ranking"] == ("lexical_fallback" if embedding_failed else "embedding")
    if embedding_failed:
        assert "cloudflare_embeddings: connection_failed" in trace["provider_failures"]
        assert body["claims"][0]["evidence"][0]["ranking_method"] == "lexical"
    if scores is None:
        assert trace["providers"]["local_onnx_nli"] == "model_missing"
        assert body["claims"][0]["evidence"][0]["nli"] is None
    else:
        assert trace["providers"]["local_onnx_nli"] == "healthy"
        assert body["claims"][0]["evidence"][0]["nli"]["entailment"] == scores[0]


TOWER_CLAIM = "The Eiffel Tower opened in 1889."


def wikipedia_passage(snippet, *, entailment=0.95, contradiction=0.01):
    return Evidence(
        title="Eiffel Tower replicas and derivatives",
        source_name="Wikipedia",
        snippet=snippet,
        independent=True,
        nli=NLI(entailment=entailment, contradiction=contradiction, neutral=1 - (entailment + contradiction)),
    )


@pytest.mark.parametrize(
    "snippet",
    [
        "The Eiffel Tower, completed in 1889, has been the inspiration for the creation "
        "of over 50 similar towers around the world.",
        "The Eiffel Tower opened in May 1889.",
        "An exhibition about the tower shows that the Eiffel Tower opened in 1889.",
        "The Eiffel Tower opened in 1889 and was visible from around Paris.",
        "Mayor offers gift to mark that the Eiffel Tower opened in 1889.",
    ],
)
def test_non_epistemic_language_does_not_veto_nli_support(snippet):
    result = local_claim_result(0, TOWER_CLAIM, [wikipedia_passage(snippet)])
    assert result.status == "SUPPORTED"
    assert response_verdict([result], 0.75, False, [])[0] == "PASS"


@pytest.mark.parametrize(
    "snippet",
    [
        "The Eiffel Tower was completed around 1889.",
        "The Eiffel Tower reportedly opened in 1889.",
        "The Eiffel Tower may have opened in 1889.",
        "If completed in 1889, the Eiffel Tower would have been the tallest tower.",
        "The Eiffel Tower opened approximately in 1889.",
        "The number of visitors to the Eiffel Tower when it opened in 1889 was about 50.",
        "Around 10% of those touring the Eiffel Tower say it opened in 1889.",
        "The Eiffel Tower was opened around May 1889.",
    ],
)
def test_qualified_evidence_alone_requires_review(snippet):
    result = local_claim_result(0, TOWER_CLAIM, [wikipedia_passage(snippet)])
    assert result.status == "INSUFFICIENT_EVIDENCE"
    assert "A hedge or conditional" in result.decision_reasons[0]
    assert response_verdict([result], 0.75, False, [])[0] == "REVIEW"


@pytest.mark.parametrize("qualified_entailment", [0.99, 0.01])
def test_clean_support_survives_a_qualified_supporting_or_neutral_passage(qualified_entailment):
    evidence = [
        wikipedia_passage("The Eiffel Tower reportedly opened in 1889.", entailment=qualified_entailment),
        wikipedia_passage(TOWER_CLAIM, entailment=0.80),
    ]
    result = local_claim_result(0, TOWER_CLAIM, evidence)
    assert result.status == "SUPPORTED"
    assert result.risk_score == pytest.approx(0.20)
    assert response_verdict([result], 0.75, False, [])[0] == "PASS"


def test_qualified_claim_still_requires_review_with_clean_support():
    result = local_claim_result(
        0, "The Eiffel Tower may have opened in 1889.", [wikipedia_passage(TOWER_CLAIM)]
    )
    assert result.status == "INSUFFICIENT_EVIDENCE"
    assert response_verdict([result], 0.75, False, [])[0] == "REVIEW"


def test_qualified_contradiction_cannot_block():
    evidence = wikipedia_passage(
        "The Eiffel Tower may have opened in 1890.", entailment=0.0, contradiction=0.99
    )
    result = local_claim_result(0, TOWER_CLAIM, [evidence])
    assert result.status == "INSUFFICIENT_EVIDENCE"
    assert response_verdict([result], 0.75, False, [])[0] == "REVIEW"


@pytest.mark.parametrize("enabled", [False, True])
def test_structured_companion_opt_in_outside_development(enabled):
    config = Settings(_env_file=None, backend_env="production", aegis_structured_verification_enabled=enabled)
    with TestClient(create_app(config)) as client:
        health = client.get("/api/health").json()
        assert health["structured_verification_enabled"] is enabled
        payload = {"claims": ["unsupported relation"]}
        result = client.post("/api/guardrail/inspect-structured", json=payload)
        assert client.post("/api/experimental/inspect-structured", json=payload).status_code == 404
    assert result.status_code == (200 if enabled else 404)
    if enabled:
        assert result.json()["scope"] == "structured_companion"
        assert result.json()["production_decision_authority"] is False
        assert result.json()["provider_accounting"] == {}
