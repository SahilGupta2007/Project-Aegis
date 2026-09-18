import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.deterministic import check, strong_conflict
from app.evidence import WikipediaRetriever
from app.main import create_app
from app.pipeline import Pipeline
from app.providers import ProviderError, RemoteModels, Transport, normalize_binary
from app.schemas import NLI, BinaryEntailment, Evidence, InspectRequest
from app.verifier import response_verdict, verify_claim
from tests.test_pipeline import FakeModels, FakeRetriever, settings


def test_wikimedia_agent_configuration(monkeypatch):
    monkeypatch.delenv("WIKIMEDIA_USER_AGENT", raising=False)
    monkeypatch.delenv("WIKIPEDIA_USER_AGENT", raising=False)
    assert Settings(_env_file=None).wikimedia_user_agent == "ProjectAegis/0.1"
    monkeypatch.setenv("WIKIPEDIA_USER_AGENT", "LegacyProject/1.0")
    assert Settings(_env_file=None).wikimedia_user_agent == "LegacyProject/1.0"
    monkeypatch.setenv("WIKIMEDIA_USER_AGENT", "ProjectAegis/0.1 (contact: https://example.test/contact)")
    assert "example.test" in Settings(_env_file=None).wikimedia_user_agent
    with pytest.raises(ValidationError):
        Settings(_env_file=None, WIKIMEDIA_USER_AGENT="Agent\r\nInjected: yes")


async def test_wikimedia_headers_empty_and_redirect():
    requests = []

    async def handler(request):
        requests.append(request)
        if request.url.params["srsearch"] == "empty":
            return httpx.Response(200, json={"query": {"search": []}})
        return httpx.Response(302, headers={"Location": "https://untrusted.example/"})

    config = settings(WIKIMEDIA_USER_AGENT="ProjectAegis/0.1")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
        retriever = WikipediaRetriever(Transport(client, config))
        assert await retriever.retrieve("empty") == []
        with pytest.raises(ProviderError, match="redirect_rejected"):
            await retriever.retrieve("https://untrusted.example/")
    assert len(requests) == 2
    assert all(r.url.host == "en.wikipedia.org" for r in requests)
    assert all(r.headers["User-Agent"] == "ProjectAegis/0.1" for r in requests)
    assert all(r.headers["Accept"] == "application/json" for r in requests)


@pytest.mark.parametrize("score", [0, 1, 0.82])
def test_binary_normalization(score):
    result = normalize_binary([{"label": "Claim", "score": score}], "Claim")
    assert result.model_dump() == {"evidence_support_score": score}


@pytest.mark.parametrize(
    "raw",
    [
        [],
        {},
        [{"label": "wrong", "score": 0.9}],
        [{"label": "Claim"}],
        [{"label": "Claim", "score": s} for s in [0.1, 0.9]],
        *[[{"label": "Claim", "score": s}] for s in [True, "0.9", -1, 2, float("nan"), float("inf")]],
    ],
)
def test_binary_rejects_malformed(raw):
    with pytest.raises((ValueError, KeyError)):
        normalize_binary(raw, "Claim")


async def test_binary_wire_contract_and_three_way_capability():
    captured = []

    async def handler(request):
        payload = json.loads(request.content)
        captured.append(payload)
        if isinstance(payload["inputs"], str):
            return httpx.Response(200, json=[{"label": "Claim", "score": 0.93}])
        return httpx.Response(
            200,
            json=[
                {"label": "neutral", "score": 0.02},
                {"label": "contradiction", "score": 0.03},
                {"label": "entailment", "score": 0.95},
            ],
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        config = Settings(_env_file=None, hf_token="test-only", hf_nli_url="")
        remote = RemoteModels(Transport(client, config), config)
        assert remote.verification_mode == "binary_entailment"
        assert isinstance(await remote.verify("Evidence", "Claim"), BinaryEntailment)
        assert captured[0] == {
            "inputs": "Evidence",
            "parameters": {"candidate_labels": ["Claim"], "hypothesis_template": "{}", "multi_label": True},
        }
        config = config.model_copy(update={"hf_nli_url": "https://example.test/nli"})
        remote = RemoteModels(Transport(client, config), config)
        assert remote.verification_mode == "three_way_nli"
        assert isinstance(await remote.verify("Evidence", "Claim"), NLI)
        assert captured[1]["inputs"] == {"text": "Evidence", "text_pair": "Claim"}


def binary_evidence(claim, passage, score=0.95, independent=True):
    return Evidence(
        source_name="Wikipedia",
        title="Test source",
        url="https://en.wikipedia.org/wiki/Test",
        snippet=passage,
        independent=independent,
        retrieval_score=0.9,
        ranking_method="embedding",
        evidence_support_score=score,
        verification_mode="binary_entailment",
        mismatches=check(claim, passage),
        deterministic_conflict=strong_conflict(claim, passage),
    )


@pytest.mark.parametrize(
    "claim,passage,score,status",
    [
        ("The Eiffel Tower opened in 1889.", "The Eiffel Tower opened in 1889.", 0.99, "SUPPORTED"),
        ("The Eiffel Tower opened in 1989.", "The Eiffel Tower opened in 1889.", 0.01, "CONTRADICTED"),
        ("The experiment succeeded.", "The experiment did not succeed.", 0.01, "CONTRADICTED"),
        ("The price was $1000.", "The price was $1,000.", 0.99, "SUPPORTED"),
        ("The distance is 5 km.", "The distance is 5 kilometers.", 0.99, "INSUFFICIENT_EVIDENCE"),
        (
            "The Eiffel Tower is painted every five years.",
            "The Eiffel Tower opened in 1889.",
            0.01,
            "INSUFFICIENT_EVIDENCE",
        ),
        (
            "Alexander Fleming liked jazz.",
            "Alexander Fleming discovered penicillin.",
            0.001,
            "INSUFFICIENT_EVIDENCE",
        ),
        (
            "The Eiffel Tower opened in 1889.",
            "The Eiffel Tower opened in 1889.",
            0.01,
            "INSUFFICIENT_EVIDENCE",
        ),
        (
            "The Eiffel Tower opened in 1989.",
            "The Eiffel Tower opened in 1889.",
            0.99,
            "INSUFFICIENT_EVIDENCE",
        ),
        ("The tower opened in 1889.", "The tower was refurbished in 1989.", 0.01, "INSUFFICIENT_EVIDENCE"),
    ],
)
def test_binary_rules(claim, passage, score, status):
    e = binary_evidence(claim, passage, score)
    result = verify_claim(0, claim, [e])
    assert result.status == status
    assert not result.score_is_calibrated
    assert e.nli is None
    if status == "CONTRADICTED":
        assert result.contradiction_strength == 0.9
        assert response_verdict([result], 0.75, False, [])[0] == "BLOCK"
        assert response_verdict([result], 0.95, False, [])[0] == "REVIEW"


def test_binary_agreement_and_context():
    claim = "The Eiffel Tower opened in 1889."
    support = binary_evidence(claim, claim)
    conflict = binary_evidence(claim, "The Eiffel Tower opened in 1989.", 0.01)
    assert verify_claim(0, claim, [support, conflict]).status == "INSUFFICIENT_EVIDENCE"
    result = verify_claim(0, claim, [support, support.model_copy()])
    assert result.supporting_evidence_count == 2
    assert result.signals.source_support_count == 1
    assert result.ambiguous_evidence_count == 0
    assert (
        verify_claim(0, claim, [binary_evidence(claim, claim, independent=False)]).status
        == "INSUFFICIENT_EVIDENCE"
    )
    assert verify_claim(0, claim, []).status == "INSUFFICIENT_EVIDENCE"
    empty = verify_claim(0, claim, [], "binary_entailment")
    assert "binary_entailment" in empty.verification_method
    weak = support.model_copy(update={"retrieval_score": 0.1})
    assert verify_claim(0, claim, [weak]).status == "INSUFFICIENT_EVIDENCE"


def test_strong_conflicts_do_not_promote_unrelated_values():
    assert strong_conflict("The tower opened in 1989.", "The tower opened in 1889.")
    assert check("The experiment succeeded.", "The experiment did not succeed.").negation_mismatch
    assert not strong_conflict(
        "The tower opened in 1889.", "The tower opened in 1889. It was refurbished in 1989."
    )
    assert not strong_conflict("The tower opened in 1889.", "The tower was refurbished in 1989.")
    assert not strong_conflict("The price was $1000.", "The price was $1,000.")
    assert not strong_conflict("The distance is 5 km.", "The distance is 5 kilometers.")
    assert not strong_conflict("The price was not 10.", "The price was not 100.")
    assert not strong_conflict("The price was $10.", "The price was \u20ac20.")


@pytest.mark.parametrize("raw", [[], {"query": None}, {"query": {"search": [{"pageid": "bad"}]}}])
async def test_malformed_retrieval_is_controlled(raw):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=raw))
    ) as client:
        with pytest.raises(ProviderError, match="invalid_evidence_output"):
            await WikipediaRetriever(Transport(client, settings())).retrieve("Tower")


async def test_malformed_binary_is_a_safe_provider_failure():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"error": "private"}))
    ) as client:
        config = Settings(_env_file=None, hf_token="test-only", hf_nli_url="")
        with pytest.raises(ProviderError, match="invalid_binary_output") as caught:
            await RemoteModels(Transport(client, config), config).verify("Evidence", "Claim")
        assert "private" not in str(caught.value)


class BinaryModels(FakeModels):
    verification_mode = "binary_entailment"

    async def verify(self, premise, hypothesis):
        if self.fail:
            raise ProviderError("huggingface_nli", "invalid_binary_output")
        return BinaryEntailment(evidence_support_score=0.98)


@pytest.mark.parametrize("fail", [False, True])
async def test_binary_pipeline_and_telemetry(fail):
    result = await Pipeline(BinaryModels(fail=fail), FakeRetriever(), settings()).inspect(
        InspectRequest(prompt="Tower"), "test"
    )
    assert result.verdict == ("REVIEW" if fail else "PASS")
    assert result.telemetry.verification_mode == "binary_entailment"
    assert result.telemetry.verifier_degraded == fail
    assert result.telemetry.verifier_status == ("degraded" if fail else "healthy")
    assert result.telemetry.retrieval_status == "healthy"
    assert result.claims[0].evidence[0].nli is None


def test_health_reports_verification_capability():
    for endpoint, mode in [("", "binary_entailment"), ("https://example.test/nli", "three_way_nli")]:
        with TestClient(create_app(settings(hf_nli_url=endpoint))) as client:
            assert client.get("/api/health").json()["verification_mode"] == mode
