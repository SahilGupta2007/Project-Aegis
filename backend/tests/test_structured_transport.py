import json

import httpx
import pytest

from app.config import Settings
from app.providers import ProviderError
from app.structured_verification import WIKIDATA_API
from benchmarks.cache import BenchmarkCache
from benchmarks.structured_transport import WikidataCacheTransport, append_record, read_records
from scripts.run_structured_verification import component_completed, nli_blocking_failures

PARAMS = {"format": "json", "maxlag": 5, "action": "wbgetclaims", "entity": "Q1", "property": "P50"}


async def request(transport):
    return await transport.json("wikidata", "GET", WIKIDATA_API, params=PARAMS)


@pytest.mark.parametrize("kind", ["maxlag", "429", "503", "timeout", "connection"])
async def test_retry_then_success_and_durable_cache(tmp_path, kind):
    calls, waits = [], []

    async def sleep(delay):
        waits.append(delay)

    async def handler(req):
        calls.append(req)
        assert req.url.params["maxlag"] == "5"
        if len(calls) == 1:
            if kind == "timeout":
                raise httpx.ReadTimeout("offline", request=req)
            if kind == "connection":
                raise httpx.ConnectError("offline", request=req)
            if kind == "maxlag":
                return httpx.Response(
                    200, headers={"Retry-After": "12"}, json={"error": {"code": "maxlag", "lag": 6}}
                )
            return httpx.Response(int(kind), headers={"Retry-After": "12"})
        return httpx.Response(200, json={"claims": {"P50": []}})

    cache = BenchmarkCache(tmp_path / "cache.sqlite")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        transport = WikidataCacheTransport(
            client, Settings(_env_file=None), cache, sleep=sleep, jitter=lambda: 0.5
        )
        assert await request(transport) == {"claims": {"P50": []}}
        assert len(calls) == 2
        assert max(waits) >= (12 if kind in {"maxlag", "429", "503"} else 5)
        assert transport.counts["requests"] == 2
        assert transport.counts["retry_requests"] == 1
        assert transport.counts["successful_requests"] == 1
        assert transport.statement_source("Q1", "P50")["retrieved_at"]
        # A new process/session reuses the persistent response and original timestamp.
        resumed = WikidataCacheTransport(client, Settings(_env_file=None), cache, sleep=sleep)
        assert await request(resumed) == {"claims": {"P50": []}}
        assert len(calls) == 2 and resumed.counts["requests"] == 0
        assert resumed.statement_source("Q1", "P50")["origin"] == "persistent_cache"
    cache.close()


@pytest.mark.parametrize(
    "retry_after,prior_wait,expected_calls", [("5", 0, 4), ("181", 0, 1), ("61", 120, 1), ("bad", 0, 4)]
)
async def test_bounded_stop_and_no_error_cache(tmp_path, retry_after, prior_wait, expected_calls):
    async def sleep(delay):
        pass

    async def handler(req):
        return httpx.Response(200, headers={"Retry-After": retry_after}, json={"error": {"code": "maxlag"}})

    cache = BenchmarkCache(tmp_path / "cache.sqlite")
    journal = tmp_path / "events.jsonl"
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        transport = WikidataCacheTransport(
            client, Settings(_env_file=None), cache, journal=journal, sleep=sleep, jitter=lambda: 0
        )
        transport.case_wait = prior_wait
        with pytest.raises(ProviderError, match="maxlag"):
            await request(transport)
        assert transport.counts["requests"] == expected_calls
        assert transport.case_wait <= 180
        assert cache.get(transport.key(PARAMS)) is None
        events = read_records(journal)
        assert len(events) == expected_calls
        assert events[-1]["stopped"] == "retry_count_or_wait_budget"
        transport.begin_case()
        assert transport.case_wait == 0
    cache.close()


async def test_nontransient_and_untrusted_requests_never_retry(tmp_path):
    async def handler(req):
        return httpx.Response(403)

    cache = BenchmarkCache(tmp_path / "cache.sqlite")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        transport = WikidataCacheTransport(client, Settings(_env_file=None), cache)
        with pytest.raises(ProviderError, match="http_403"):
            await request(transport)
        assert transport.counts["requests"] == 1
        with pytest.raises(ProviderError, match="untrusted"):
            await transport.json("wikidata", "GET", WIKIDATA_API, params={"action": "wbsearchentities"})
    cache.close()


def test_interrupted_last_row_preserves_completed_rows_and_fragment(tmp_path):
    path = tmp_path / "rows.jsonl"
    append_record(path, {"id": "s01"})
    with path.open("ab") as handle:
        handle.write(b'{"id": "s02')
    assert read_records(path) == [{"id": "s01"}]
    assert path.with_suffix(".interrupted").exists()
    append_record(path, {"id": "s02"})
    assert len(read_records(path)) == 2
    path.write_text("not json\n" + json.dumps({"id": "s02"}), encoding="utf-8")
    with pytest.raises(ValueError):
        read_records(path)


def test_independent_components_resume_and_overlength_is_abstention():
    row = {
        "structured": {"status": "STRUCTURED_ERROR"},
        "nli": {"provider_failures": ["local_nli: input_too_long_no_truncation"]},
    }
    assert component_completed(row, "nli")
    assert not component_completed(row, "structured")
    assert not component_completed(row, "both")
    row["nli"]["provider_failures"].append("cloudflare_embeddings: rate_limited")
    assert not component_completed(row, "nli")
    assert nli_blocking_failures(row["nli"]) == ["cloudflare_embeddings: rate_limited"]


def test_valid_final_record_without_newline_can_resume(tmp_path):
    path = tmp_path / "rows.jsonl"
    path.write_bytes(b'{"id":"s01"}')
    assert read_records(path) == [{"id": "s01"}]
    append_record(path, {"id": "s02"})
    assert read_records(path) == [{"id": "s01"}, {"id": "s02"}]
