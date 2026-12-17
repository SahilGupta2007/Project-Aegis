import json

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app
from app.pipeline import Pipeline
from app.providers import ProviderError, RemoteModels, Transport
from app.schemas import InspectRequest
from tests.test_pipeline import FakeModels, FakeRetriever

ACCOUNT = "a" * 32
MODEL = "@cf/baai/bge-small-en-v1.5"


def settings(**kwargs):
    return Settings(
        _env_file=None,
        **{
            "aegis_embedding_provider": "cloudflare",
            "aegis_primary_verifier": "huggingface_legacy",
            **kwargs,
        },
    )


def result(count: int, *, pooling: str = "mean"):
    vectors = []
    for index in range(count):
        vector = [0.0] * 384
        vector[index] = 1.0
        vectors.append(vector)
    return {
        "success": True,
        "errors": [],
        "result": {"shape": [count, 384], "data": vectors, "pooling": pooling},
    }


def error(status: int, code: int, *, retry_after: str | None = None):
    return httpx.Response(
        status,
        json={"success": False, "errors": [{"code": code, "message": "private provider detail"}]},
        headers={"Retry-After": retry_after} if retry_after else None,
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("aegis_embedding_provider", "other"),
        ("cloudflare_account_id", "not-an-account"),
        ("cloudflare_embedding_model", "@cf/other/model"),
        ("cloudflare_embedding_pooling", "max"),
    ],
)
def test_configuration_rejects_untrusted_values(field, value):
    with pytest.raises(ValidationError):
        settings(**{field: value})


@pytest.mark.parametrize("missing", ["cloudflare_account_id", "cloudflare_api_token"])
async def test_missing_cloudflare_credentials_do_not_call_provider(missing):
    config = settings(
        cloudflare_account_id="" if missing == "cloudflare_account_id" else ACCOUNT,
        cloudflare_api_token="" if missing == "cloudflare_api_token" else "local-test",
    )

    def handler(_request):
        pytest.fail("Missing credentials caused a network request")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        remote = RemoteModels(Transport(client, config), config)
        with pytest.raises(ProviderError, match="not_configured"):
            await remote.embed(["claim"])


async def test_obviously_overlong_model_input_is_rejected_locally():
    config = settings(cloudflare_account_id=ACCOUNT, cloudflare_api_token="local-test")

    def handler(_request):
        pytest.fail("Oversized input caused a network request")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderError, match="input_bounds"):
            await RemoteModels(Transport(client, config), config).embed(["a " * 513])


async def test_cloudflare_batch_endpoint_payload_order_and_normalization():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=result(2))

    config = settings(cloudflare_account_id=ACCOUNT, cloudflare_api_token="local-test")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        remote = RemoteModels(Transport(client, config), config)
        vectors = await remote.embed(["first", "second"])
        assert vectors.shape == (2, 384)
        np.testing.assert_array_equal(vectors[:, :2], [[1, 0], [0, 1]])
        assert remote.verification_mode == "binary_entailment"
    assert len(requests) == 1
    assert str(requests[0].url) == f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/run/{MODEL}"
    assert requests[0].headers["Authorization"] == "Bearer local-test"
    assert json.loads(requests[0].content) == {"text": ["first", "second"], "pooling": "mean"}


async def test_cloudflare_single_text_and_explicit_cls_pooling():
    config = settings(
        cloudflare_account_id=ACCOUNT, cloudflare_api_token="local-test", cloudflare_embedding_pooling="cls"
    )

    def handler(request):
        assert json.loads(request.content)["pooling"] == "cls"
        return httpx.Response(200, json=result(1, pooling="cls"))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert (await RemoteModels(Transport(client, config), config).embed(["one"])).shape == (1, 384)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda raw: raw.update(success=False),
        lambda raw: raw.pop("result"),
        lambda raw: raw["result"].pop("data"),
        lambda raw: raw["result"].update(data=[]),
        lambda raw: raw["result"].update(shape=[1, 383]),
        lambda raw: raw["result"]["data"][0].pop(),
        lambda raw: raw["result"]["data"][0].__setitem__(0, float("nan")),
        lambda raw: raw["result"]["data"][0].__setitem__(0, float("inf")),
        lambda raw: raw["result"]["data"][0].__setitem__(0, True),
        lambda raw: raw["result"].update(data=[[0.0] * 384]),
        lambda raw: raw["result"].update(pooling="cls"),
    ],
)
async def test_invalid_cloudflare_output_never_becomes_a_vector(mutate):
    raw = result(1)
    mutate(raw)
    config = settings(cloudflare_account_id=ACCOUNT, cloudflare_api_token="local-test")
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=raw))
    ) as client:
        with pytest.raises(ProviderError, match="invalid_"):
            await RemoteModels(Transport(client, config), config).embed(["one"])


async def test_malformed_json_is_sanitized():
    config = settings(cloudflare_account_id=ACCOUNT, cloudflare_api_token="local-test")
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"private malformed"))
    ) as client:
        with pytest.raises(ProviderError, match="invalid_json") as caught:
            await RemoteModels(Transport(client, config), config).embed(["one"])
    assert "private" not in str(caught.value)


@pytest.mark.parametrize(
    "status,upstream,expected",
    [
        (400, 5007, "invalid_configuration"),
        (400, 5004, "http_400"),
        (401, 0, "authentication_failed"),
        (403, 3023, "access_denied"),
        (403, 5035, "invalid_configuration"),
        (404, 3042, "invalid_configuration"),
        (429, 3036, "quota_exhausted"),
        (429, 0, "rate_limited"),
        (500, 0, "http_500"),
        (503, 0, "http_503"),
    ],
)
async def test_provider_errors_are_classified_without_leaking_body(status, upstream, expected, monkeypatch):
    async def no_sleep(_seconds):
        pass

    monkeypatch.setattr("app.providers.asyncio.sleep", no_sleep)
    config = settings(cloudflare_account_id=ACCOUNT, cloudflare_api_token="local-test")
    calls = 0

    def handler(_request):
        nonlocal calls
        calls += 1
        return error(status, upstream)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderError) as caught:
            await RemoteModels(Transport(client, config), config).embed(["one"])
    assert caught.value.code == expected
    assert "private" not in str(caught.value)
    assert calls == (3 if expected in {"rate_limited", "http_503"} else 1)


async def test_temporary_capacity_retries_once_after_retry_after(monkeypatch):
    waits = []
    calls = 0

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr("app.providers.asyncio.sleep", fake_sleep)

    def handler(_request):
        nonlocal calls
        calls += 1
        return error(429, 3040, retry_after="1") if calls == 1 else httpx.Response(200, json=result(1))

    config = settings(cloudflare_account_id=ACCOUNT, cloudflare_api_token="local-test")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert (await RemoteModels(Transport(client, config), config).embed(["one"])).shape == (1, 384)
    assert calls == 2 and waits == [1]


@pytest.mark.parametrize("retry_after,expected_calls", [("1", 3), ("60", 1)])
async def test_capacity_retry_is_bounded(monkeypatch, retry_after, expected_calls):
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr("app.providers.asyncio.sleep", fake_sleep)
    calls = 0

    def handler(_request):
        nonlocal calls
        calls += 1
        return error(429, 3040, retry_after=retry_after)

    config = settings(cloudflare_account_id=ACCOUNT, cloudflare_api_token="local-test")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderError, match="capacity_unavailable"):
            await RemoteModels(Transport(client, config), config).embed(["one"])
    assert calls == expected_calls
    assert waits == ([1, 1] if expected_calls == 3 else [])


async def test_timeout_is_a_safe_provider_error():
    def handler(_request):
        raise httpx.ReadTimeout("private request data")

    config = settings(cloudflare_account_id=ACCOUNT, cloudflare_api_token="local-test")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderError, match="timeout") as caught:
            await RemoteModels(Transport(client, config), config).embed(["one"])
    assert "private" not in str(caught.value)


async def test_cloudflare_error_does_not_log_token_or_upstream_message(caplog):
    config = settings(cloudflare_account_id=ACCOUNT, cloudflare_api_token="secret-test-only")
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _request: error(429, 3036))) as client:
        with pytest.raises(ProviderError, match="quota_exhausted"):
            await RemoteModels(Transport(client, config), config).embed(["one"])
    assert "secret-test-only" not in caplog.text
    assert "private provider detail" not in caplog.text


async def test_embedding_failure_skips_bart_and_cannot_block():
    class FailedCloudflare(FakeModels):
        async def embed(self, _texts):
            raise ProviderError("cloudflare_embeddings", "quota_exhausted")

        async def verify(self, _premise, _hypothesis):
            pytest.fail("BART should not run without a valid relevance signal")

    config = settings()
    result = await Pipeline(FailedCloudflare("contra"), FakeRetriever(), config).inspect(
        InspectRequest(prompt="When did the Eiffel Tower open?"), "test"
    )
    assert result.verdict == "REVIEW"
    assert result.claims[0].status == "INSUFFICIENT_EVIDENCE"
    assert result.claims[0].evidence[0].evidence_support_score is None
    assert result.telemetry.providers["cloudflare_embeddings"] == "quota_exhausted"
    assert result.telemetry.providers["huggingface_nli"] == "not_used"
    assert result.telemetry.embedding_status == "degraded"


async def test_cloudflare_success_does_not_hide_bart_quota_failure():
    class BartExhausted(FakeModels):
        async def verify(self, _premise, _hypothesis):
            raise ProviderError("huggingface_nli", "http_402")

    result = await Pipeline(BartExhausted(), FakeRetriever(), settings()).inspect(
        InspectRequest(prompt="When did the Eiffel Tower open?"), "test"
    )
    assert result.verdict == "REVIEW"
    assert result.telemetry.providers["cloudflare_embeddings"] == "healthy"
    assert result.telemetry.providers["huggingface_nli"] == "http_402"
    assert result.telemetry.embedding_model == MODEL
    assert result.telemetry.embedding_pooling == "mean"
    assert result.telemetry.embedding_dimension == 384


def test_health_configuration_is_not_a_live_success():
    config = settings(
        cloudflare_account_id=ACCOUNT,
        cloudflare_api_token="secret-test-only",
        groq_api_key="secret-test-only",
        hf_token="secret-test-only",
    )
    with TestClient(create_app(config)) as client:
        health = client.get("/api/health").json()
    assert health["status"] == "configured"
    assert health["embedding_provider"] == "cloudflare"
    assert health["embedding_pooling"] == "mean"
    assert health["embedding_dimension"] == 384
    assert health["providers"]["cloudflare_embeddings"] == "configured"
    assert health["provider_observations"] == {}
    assert "secret-test-only" not in json.dumps(health)


def test_hugging_face_remains_the_default_provider():
    config = Settings(_env_file=None)
    assert config.aegis_embedding_provider == "huggingface"
