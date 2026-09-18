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
