import asyncio
import json

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.evidence import WikipediaRetriever
from app.main import create_app
from app.pipeline import Pipeline
from app.providers import ExtractionDiagnostics, ProviderError, RemoteModels, Transport
from app.schemas import NLI, AtomicClaim, Evidence, Generation, InspectRequest


class FakeModels:
    verification_mode = "three_way_nli"

    def __init__(self, kind="support", fail="", grounding=False):
        self.kind, self.fail, self.grounding = kind, fail, grounding
        self.embedded: list[str] = []

    async def generate(self, prompt):
        if self.fail == "groq":
            raise ProviderError("groq", "rate_limited", 429)
        return Generation(
            answer="The Eiffel Tower opened in 1889.",
            claims=[
                AtomicClaim(
                    text="The Eiffel Tower opened in 1889.",
                    verifiable=True,
                    claim_type="factual",
                    source_sentence_index=0,
                    source_quote="opened in 1889",
                    contextualized=False,
                )
            ],
        ), ExtractionDiagnostics(
            grounding_warning=self.grounding,
            discarded_claim_count=int(self.grounding),
        )

    async def embed(self, texts):
        self.embedded = texts
        if self.fail == "embedding":
            raise ProviderError("huggingface_embeddings", "timeout", 504)
        return np.tile([1.0, 0.0], (len(texts), 1))

    async def verify(self, premise, hypothesis):
        if self.fail == "nli":
            raise ProviderError("huggingface_nli", "timeout", 504)
        return NLI(
            entailment=0.95 if self.kind == "support" else 0.02,
            contradiction=0.95 if self.kind == "contra" else 0.02,
            neutral=0.03,
        )


class FakeRetriever:
    def __init__(self, empty=False, fail=False):
        self.empty, self.fail = empty, fail

    async def retrieve(self, claim):
        if self.fail:
            raise ProviderError("wikipedia", "timeout", 504)
        return (
            []
            if self.empty
            else [
                Evidence(
                    source_name="Wikipedia",
                    title="Eiffel Tower",
                    url="https://en.wikipedia.org/wiki/Eiffel_Tower",
                    snippet="The Eiffel Tower opened in 1889.",
                    retrieval_score=0.9,
                )
            ]
        )


def settings(**kwargs):
    return Settings(
        _env_file=None, groq_api_key="", hf_token="", aegis_primary_verifier="huggingface_legacy", **kwargs
    )


@pytest.mark.parametrize(
    "kind,fail,empty,expected",
    [
        ("support", "", False, "PASS"),
        ("contra", "", False, "BLOCK"),
        ("support", "nli", False, "REVIEW"),
        ("support", "embedding", False, "REVIEW"),
        ("support", "", True, "REVIEW"),
    ],
)
async def test_pipeline(kind, fail, empty, expected):
    models = FakeModels(kind, fail)
    pipeline = Pipeline(models, FakeRetriever(empty), settings())
    result = await pipeline.inspect(InspectRequest(prompt="When did the tower open?"), "test")
    assert result.verdict == expected
    assert result.telemetry.total_latency_ms >= 0
    assert not result.score_is_calibrated
    assert result.telemetry.extraction_mode == "standard"
    assert not result.telemetry.contextualization_used
    assert result.telemetry.retry_count == result.telemetry.claim_retry_count
    assert result.telemetry.coverage_warning == result.telemetry.claim_coverage_warning
    assert result.telemetry.grounding_warning == result.telemetry.claim_grounding_warning
    assert not result.telemetry.extraction_failure
    if fail:
        assert result.telemetry.provider_failures
    if fail == "embedding":
        assert result.claims[0].evidence[0].ranking_method == "lexical"
    if fail == "nli":
        assert result.claims[0].evidence[0].nli is None
    if not fail and not empty:
        assert len(models.embedded) == 1  # Claim and identical evidence share an embedding.
        assert result.claims[0].source_sentence_index == 0
        assert result.claims[0].source_quote == "opened in 1889"


async def test_grounding_uncertainty_forces_review_not_block():
    result = await Pipeline(FakeModels("contra", grounding=True), FakeRetriever(), settings()).inspect(
        InspectRequest(prompt="When did the tower open?"), "test"
    )
    assert result.verdict == "REVIEW"
    assert result.telemetry.claim_grounding_warning
    assert result.telemetry.discarded_claim_count == 1


async def test_grounding_uncertainty_forces_review_with_optional_risk_model():
    class FakeRiskModel:
        def predict(self, features):
            return 0.99

    result = await Pipeline(
        FakeModels("contra", grounding=True), FakeRetriever(), settings(), FakeRiskModel()
    ).inspect(InspectRequest(prompt="When did the tower open?"), "test")
    assert result.verdict == "REVIEW"
    assert result.risk_score_kind == "learned_uncalibrated_risk"


async def test_context_does_not_replace_independent_evidence():
    result = await Pipeline(FakeModels(), FakeRetriever(fail=True), settings()).inspect(
        InspectRequest(prompt="Tower", context="The Eiffel Tower opened in 1889."), "test"
    )
    assert result.verdict == "REVIEW"
    assert result.claims[0].status == "INSUFFICIENT_EVIDENCE"
    assert not result.claims[0].evidence[0].independent


def test_health_validation_and_endpoint():
    config = settings()
    with TestClient(create_app(config, Pipeline(FakeModels(), FakeRetriever(), config))) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "degraded"
        assert health.json()["providers"]["groq"] == "not_configured"
        assert "groq_api_key" not in health.text
        invalid = client.post("/api/guardrail/inspect", json={"prompt": "secret prompt", "threshold": 2})
        assert invalid.status_code == 422
        assert "secret prompt" not in invalid.text
        response = client.post("/api/guardrail/inspect", json={"prompt": "Tower"})
        assert response.status_code == 200, response.text
        assert response.json()["verdict"] == "PASS"
        assert response.headers["X-Request-ID"] == response.json()["request_id"]
        assert response.headers["Cache-Control"] == "no-store"
        huge = client.post("/api/guardrail/inspect", content=b"x" * 80001)
        assert huge.status_code == 413
        allowed = client.options(
            "/api/guardrail/inspect",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
        )
        assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
        forbidden = client.options(
            "/api/guardrail/inspect",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
        )
        assert "access-control-allow-origin" not in forbidden.headers


def test_generation_rate_limit_endpoint():
    config = settings()
    with TestClient(create_app(config, Pipeline(FakeModels(fail="groq"), FakeRetriever(), config))) as client:
        response = client.post("/api/guardrail/inspect", json={"prompt": "Tower"})
        assert response.status_code == 429
        assert response.json()["error"] == "rate_limited"


def test_missing_keys_is_controlled():
    with TestClient(create_app(settings())) as client:
        response = client.post("/api/guardrail/inspect", json={"prompt": "Tower"})
        assert response.status_code == 503
        assert response.json()["error"] == "not_configured"


def test_overall_timeout_cancels_work():
    class SlowPipeline:
        cancelled = False

        async def inspect(self, *args):
            try:
                await asyncio.sleep(10)
            finally:
                self.cancelled = True

    slow = SlowPipeline()
    with TestClient(create_app(settings(inspection_timeout_seconds=0.01), slow)) as client:
        response = client.post("/api/guardrail/inspect", json={"prompt": "Tower"})
        assert response.status_code == 504
        assert slow.cancelled
        assert client.app.state.active == 0


async def test_http_timeout_is_sanitized():
    async def handler(request):
        raise httpx.ReadTimeout("sensitive provider diagnostics")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderError) as caught:
            await Transport(client, settings()).json("wikipedia", "GET", "https://en.wikipedia.org/w/api.php")
        assert caught.value.code == "timeout"
        assert "sensitive" not in str(caught.value)


async def test_structured_fallback_bounded():
    calls = []

    async def handler(request):
        calls.append(json.loads(request.content))
        if len(calls) == 1:
            return httpx.Response(400)
        content = {"answer": "Hello!"} if len(calls) == 2 else {"claims": []}
        return httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}]},
        )

    config = Settings(_env_file=None, groq_api_key="test-only")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        generation, diagnostics = await RemoteModels(Transport(client, config), config).generate("Hello")
    assert generation.answer == "Hello!"
    assert diagnostics.retry_count == 0
    assert len(calls) == 3
    assert calls[0]["response_format"]["type"] == "json_schema"
    assert calls[1]["response_format"]["type"] == "json_object"
    assert calls[2]["response_format"]["type"] == "json_schema"
    assert "Answer the user's question" in calls[0]["messages"][0]["content"]
    assert "background knowledge" in calls[2]["messages"][0]["content"]


async def test_extraction_provider_failure_preserves_answer_for_review():
    calls = 0

    async def handler(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": json.dumps({"answer": "A generated answer."})},
                        }
                    ]
                },
            )
        return httpx.Response(429)

    config = Settings(_env_file=None, groq_api_key="test-only")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        generation, diagnostics = await RemoteModels(Transport(client, config), config).generate("Question")
    assert generation.answer == "A generated answer."
    assert generation.claims == []
    assert diagnostics.extraction_failed and diagnostics.grounding_warning
    assert diagnostics.provider_error == "groq: rate_limited"


async def test_nli_pair_payload_and_embedding_validation():
    captured = []

    async def handler(request):
        payload = json.loads(request.content)
        captured.append(payload)
        if isinstance(payload["inputs"], dict):
            return httpx.Response(
                200,
                json=[
                    {"label": "neutral", "score": 0.1},
                    {"label": "entailment", "score": 0.8},
                    {"label": "contradiction", "score": 0.1},
                ],
            )
        return httpx.Response(200, json=[[1, 2, 3]])

    config = Settings(_env_file=None, hf_token="test-only")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        remote = RemoteModels(Transport(client, config), config)
        result = await remote.nli("evidence", "claim")
        assert result.entailment == 0.8
        assert captured[0]["inputs"] == {"text": "evidence", "text_pair": "claim"}
        with pytest.raises(ProviderError, match="invalid_vectors"):
            await remote.embed(["claim"])


async def test_nli_reports_incompatible_pair_endpoint():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(400, json={"error": "private"}))
    ) as client:
        config = Settings(_env_file=None, hf_token="test-only")
        remote = RemoteModels(Transport(client, config), config)
        with pytest.raises(ProviderError, match="incompatible_endpoint") as caught:
            await remote.nli("evidence", "claim")
        assert "private" not in str(caught.value)


async def test_wikipedia_sanitizes_and_bounds():
    calls = []

    async def handler(request):
        calls.append(request)
        if "list" in request.url.params:
            return httpx.Response(200, json={"query": {"search": [{"pageid": 1}]}})
        return httpx.Response(
            200,
            json={
                "query": {
                    "pages": [
                        {
                            "title": "Eiffel Tower",
                            "extract": "<b>The Eiffel Tower opened in 1889.</b> The Eiffel Tower opened in 1889.",
                        }
                    ]
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await WikipediaRetriever(Transport(client, settings())).retrieve(
            "The Eiffel Tower opened in 1989."
        )
    assert len(calls) == 2
    assert len(result) == 1
    assert "<b>" not in result[0].snippet
    assert "1989" not in calls[0].url.params["srsearch"]
    assert all(c.url.host == "en.wikipedia.org" for c in calls)
