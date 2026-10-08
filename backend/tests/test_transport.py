import asyncio

import httpx
import pytest

from app.config import Settings
from app.providers import ProviderError, Transport


async def test_outbound_concurrency_is_bounded():
    active = peak = 0

    async def handler(request):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return httpx.Response(200, json={"ok": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        transport = Transport(client, Settings(_env_file=None, max_concurrency=2))
        await asyncio.gather(*(transport.json("test", "GET", "https://example.test") for _ in range(9)))
    assert peak == 2
    assert active == 0


@pytest.mark.parametrize(
    "status,body,code",
    [
        (200, b"x" * 2_000_001, "response_too_large"),
        (302, b"", "redirect_rejected"),
        (200, b"<html>not json</html>", "invalid_json"),
        (429, b"private raw message", "rate_limited"),
    ],
    ids=["oversized", "redirect", "invalid-json", "rate-limit"],
)
async def test_untrusted_upstream_responses(status, body, code):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(status, content=body))
    ) as client:
        with pytest.raises(ProviderError) as exc:
            await Transport(client, Settings(_env_file=None)).json("test", "GET", "https://example.test")
        assert exc.value.code == code
        assert "private" not in str(exc.value)


async def test_rate_limit_retry_after_is_exposed_without_retrying():
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(429, headers={"Retry-After": "17"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderError) as exc:
            await Transport(client, Settings(_env_file=None)).json("groq", "GET", "https://example.test")
    assert calls == 1
    assert exc.value.retry_after_seconds == 17


async def test_rate_limit_headers_are_sanitized_and_captured():
    headers = {
        "Retry-After": "1",
        "X-RateLimit-Limit-Requests": "30",
        "X-RateLimit-Remaining-Requests": "0",
        "X-RateLimit-Reset-Requests": "2s",
        "X-RateLimit-Remaining-Tokens": "900",
        "Authorization": "must-not-survive",
    }

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(429, headers=headers))
    ) as client:
        transport = Transport(client, Settings(_env_file=None), capture_rate_limits=True)
        with pytest.raises(ProviderError) as exc:
            await transport.json("groq", "GET", "https://example.test")
    assert exc.value.rate_limit_metadata == {
        "retry-after": "1",
        "x-ratelimit-limit-requests": "30",
        "x-ratelimit-remaining-requests": "0",
        "x-ratelimit-reset-requests": "2s",
        "x-ratelimit-remaining-tokens": "900",
    }
    assert "authorization" not in str(transport.rate_limit_events).casefold()
    assert transport.rate_limit_events[0]["status_code"] == 429


async def test_groq_usage_is_captured_without_response_content():
    response = {
        "choices": [{"message": {"content": "private response"}}],
        "usage": {"prompt_tokens": 900, "completion_tokens": 300, "total_tokens": 1200},
    }
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=response))
    ) as client:
        transport = Transport(client, Settings(_env_file=None), capture_rate_limits=True)
        await transport.json("groq", "GET", "https://example.test")
    assert transport.rate_limit_events == [
        {
            "status_code": 200,
            "headers": {},
            "usage": {"prompt_tokens": 900, "completion_tokens": 300, "total_tokens": 1200},
        }
    ]
    assert "private response" not in str(transport.rate_limit_events)
