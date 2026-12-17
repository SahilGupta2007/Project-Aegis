import asyncio

import httpx
import pytest

from app.config import Settings
from app.evidence import WikipediaRetriever
from app.local_nli import LocalNLI
from app.pipeline import Pipeline
from app.providers import ProviderError, RemoteModels, Transport
from app.schemas import InspectRequest
from tests.test_cloudflare import ACCOUNT, result
from tests.test_pipeline import FakeRetriever
from tests.test_primary_verifier import LocalOnlyModels


@pytest.fixture(autouse=True)
def retry_without_wall_clock_wait(monkeypatch):
    sleep = asyncio.sleep

    async def yield_once(_seconds):
        await sleep(0)

    monkeypatch.setattr("app.providers.asyncio.sleep", yield_once)


@pytest.mark.parametrize("exception", [httpx.RemoteProtocolError, httpx.ConnectError])
async def test_wikipedia_recovers_with_same_user_agent(exception, caplog):
    settings = Settings(_env_file=None, wikimedia_user_agent="Aegis test (offline)")
    calls = []

    def handler(request):
        calls.append(request)
        assert request.headers["User-Agent"] == settings.wikimedia_user_agent
        if len(calls) == 1:
            raise exception("private exception text")
        if "list" in request.url.params:
            return httpx.Response(200, json={"query": {"search": [{"pageid": 1}]}})
        return httpx.Response(
            200,
            json={"query": {"pages": [{"title": "Tower", "extract": "The Eiffel Tower opened in 1889."}]}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        evidence = await WikipediaRetriever(Transport(client, settings)).retrieve(
            "The Eiffel Tower opened in 1889."
        )
    assert len(calls) == 3
    assert evidence[0].snippet == "The Eiffel Tower opened in 1889."
    assert exception.__name__ in caplog.text and "private exception text" not in caplog.text


async def local_scores(self, pairs, timeout):
    return [{"entailment_score": 0.95, "contradiction_score": 0.01, "neutral_score": 0.04} for _ in pairs]


async def test_wikipedia_maxlag_stops_when_provider_wait_exceeds_budget():
    attempts = 0

    def handler(request):
        nonlocal attempts
        attempts += 1
        return httpx.Response(200, headers={"Retry-After": "10"}, json={"error": {"code": "maxlag"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        transport = Transport(client, Settings(_env_file=None))
        with pytest.raises(ProviderError, match="rate_limited") as failure:
            await WikipediaRetriever(transport).retrieve("The Eiffel Tower opened in 1889.")
    assert attempts == 1
    assert failure.value.retry_after_seconds == 10


@pytest.mark.parametrize("recovers", [True, False])
async def test_cloudflare_retries_then_uses_embedding_or_lexical_ranking(recovers, monkeypatch, caplog):
    monkeypatch.setattr(LocalNLI, "predict_async", local_scores)
    config = Settings(
        _env_file=None,
        aegis_embedding_provider="cloudflare",
        cloudflare_account_id=ACCOUNT,
        cloudflare_api_token="mock-transport-token",
    )
    attempts = 0

    def handler(request):
        nonlocal attempts
        attempts += 1
        if recovers and attempts == 2:
            return httpx.Response(200, json=result(1))
        raise httpx.ReadError(request.headers["Authorization"])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        models = LocalOnlyModels()
        models.embed = RemoteModels(Transport(client, config), config).embed
        pipeline = Pipeline(models, FakeRetriever(), config)
        try:
            response = await pipeline.inspect(InspectRequest(prompt="Tower"), "test")
        finally:
            pipeline.local_nli.model.close()
    assert attempts == (2 if recovers else 3)
    assert response.verdict == "PASS"
    assert response.telemetry.retrieval_ranking == ("embedding" if recovers else "lexical_fallback")
    assert response.telemetry.providers["cloudflare_embeddings"] == (
        "healthy" if recovers else "connection_failed"
    )
    assert "mock-transport-token" not in caplog.text


async def test_partial_wikipedia_failure_preserves_other_claim_and_caps_concurrency(monkeypatch):
    monkeypatch.setattr(LocalNLI, "predict_async", local_scores)
    config = Settings(_env_file=None)
    other_claims = ["London is in England.", "Tokyo is in Japan.", "Oslo is in Norway."]

    class MultipleClaims(LocalOnlyModels):
        async def generate(self, prompt):
            generation, diagnostics = await super().generate(prompt)
            generation.answer += " " + " ".join(other_claims)
            generation.claims.extend(
                generation.claims[0].model_copy(update={"text": text}) for text in other_claims
            )
            return generation, diagnostics

    class PartialRetriever(FakeRetriever):
        active = peak = 0

        async def retrieve(self, claim):
            self.active += 1
            self.peak = max(self.peak, self.active)
            try:
                await asyncio.sleep(0)
                if claim in other_claims:
                    raise ProviderError("wikipedia", "connection_failed")
                return await super().retrieve(claim)
            finally:
                self.active -= 1

    retriever = PartialRetriever()
    pipeline = Pipeline(MultipleClaims(), retriever, config)
    try:
        response = await pipeline.inspect(InspectRequest(prompt="Locations"), "test")
    finally:
        pipeline.local_nli.model.close()
    assert retriever.peak == 2
    assert response.verdict == "REVIEW"
    assert response.claims[0].status == "SUPPORTED"
    assert response.claims[0].evidence
    assert all(c.status == "INSUFFICIENT_EVIDENCE" and not c.evidence for c in response.claims[1:])
    assert response.telemetry.providers["wikipedia"] == "connection_failed"
