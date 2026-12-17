"""Batch-only public Wikidata cache, pacing and bounded retry; no decision logic."""

import asyncio
import hashlib
import json
import os
import random
from collections import Counter
from datetime import datetime, timezone
from time import monotonic, perf_counter

from app.providers import ProviderError, Transport, retry_after_seconds
from app.structured_verification import WIKIDATA_API


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def append_record(path, value):
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def read_records(path):
    """Recover only an interrupted final write; never conceal corruption in earlier rows."""
    if not path.exists():
        return []
    raw = path.read_bytes()
    lines = raw.splitlines(keepends=True)
    rows = []
    for index, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except (ValueError, UnicodeError):
            if index != len(lines) - 1 or line.endswith(b"\n"):
                raise
            with path.with_suffix(".interrupted").open("ab") as handle:
                handle.write(line + b"\n")
            path.write_bytes(b"".join(lines[:index]))
            return rows
    if raw and not raw.endswith(b"\n"):
        with path.open("ab") as handle:
            handle.write(b"\n")
    return rows


class WikidataCacheTransport(Transport):
    # Four attempts, <=180 seconds total backoff per case, >=1s between HTTP starts.
    MAX_RETRIES = 3
    WAIT_BUDGET = 180.0

    def __init__(self, client, settings, cache, *, journal=None, sleep=asyncio.sleep, jitter=None):
        super().__init__(client, settings)
        self.cache, self.counts = cache, Counter()
        self.journal, self.sleep = journal, sleep
        self.jitter = jitter or (lambda: random.uniform(0, 1))
        self.lock = asyncio.Lock()
        self.next_request = 0.0
        self.case_wait = 0.0
        self.sources = {}
        self.events = []
        self.response_metadata = {}
        client.event_hooks["response"].append(self.capture_response)

    async def capture_response(self, response):
        if response.url.host == "www.wikidata.org":
            self.response_metadata = {
                "http_status": response.status_code,
                "headers": {
                    k: v
                    for k, v in response.headers.items()
                    if k.lower() in {"retry-after", "x-database-lag"}
                },
            }

    @staticmethod
    def key(params):
        return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()

    def begin_case(self):
        self.case_wait = 0.0

    def statement_source(self, qid, prop):
        key = self.key(
            {"format": "json", "maxlag": 5, "action": "wbgetclaims", "entity": qid, "property": prop}
        )
        return self.sources.get(key)

    def record(self, event):
        self.events.append(event)
        if self.journal:
            append_record(self.journal, event)

    async def json(self, provider, method, url, **kwargs):
        params = kwargs.get("params", {})
        if provider != "wikidata" or url != WIKIDATA_API or method != "GET" or params.get("maxlag") != 5:
            raise ProviderError(provider, "untrusted_evaluation_request")
        key = self.key(params)
        async with self.lock:
            cached = self.cache.get(key)
            if cached is not None:
                self.counts["response_cache_hits"] += 1
                self.last_rate_limit_metadata[provider] = {}
                self.sources[key] = {
                    "origin": "persistent_cache",
                    "retrieved_at": self.cache.get("timestamp:" + key),
                    "observed_at": utc_now(),
                    "request": params,
                    "cache_key": key,
                }
                self.record(self.sources[key])
                return cached
            for attempt in range(self.MAX_RETRIES + 1):
                await self.sleep(max(0, self.next_request - monotonic()))
                self.counts["requests"] += 1
                if attempt:
                    self.counts["retry_requests"] += 1
                started = perf_counter()
                self.response_metadata = {}
                event = {"observed_at": utc_now(), "request": params, "attempt": attempt + 1}
                try:
                    result = await super().json(provider, method, url, **kwargs)
                    if not isinstance(result, dict):
                        raise ProviderError(provider, "invalid_response")
                    error = result.get("error")
                    if "error" in result:
                        code = error.get("code", "api_error") if isinstance(error, dict) else "api_error"
                        event["api_error"] = error
                        self.counts["api_" + code] += 1
                        raise ProviderError(
                            provider,
                            code,
                            retry_after_seconds=retry_after_seconds(
                                self.last_rate_limit_metadata.get(provider, {}).get("retry-after")
                            ),
                            rate_limit_metadata=self.last_rate_limit_metadata.get(provider, {}),
                        )
                except ProviderError as exc:
                    self.counts[exc.code] += 1
                    event.update(error=exc.code, retry_after_seconds=exc.retry_after_seconds)
                    delay = max(5 * 2**attempt, exc.retry_after_seconds or 0) + self.jitter()
                    retryable = exc.code in {
                        "maxlag",
                        "ratelimited",
                        "rate_limited",
                        "http_503",
                        "timeout",
                        "connection_failed",
                    }
                    if (
                        not retryable
                        or attempt == self.MAX_RETRIES
                        or self.case_wait + delay > self.WAIT_BUDGET
                    ):
                        event["stopped"] = "retry_count_or_wait_budget" if retryable else "nontransient_error"
                        raise
                    event["wait_seconds"] = delay
                    self.case_wait += delay
                    self.counts["retry_wait_seconds"] += delay
                    print(
                        f"Wikidata {exc.code}; bounded wait {delay:.2f}s, retry {attempt + 1}/{self.MAX_RETRIES}",
                        flush=True,
                    )
                    await self.sleep(delay)
                else:
                    retrieved = utc_now()
                    self.cache.put(key, "wikidata_public_response", result)
                    self.cache.put("timestamp:" + key, "wikidata_retrieval_timestamp", retrieved)
                    self.sources[key] = {
                        "origin": "live_api",
                        "retrieved_at": retrieved,
                        "request": params,
                        "cache_key": key,
                    }
                    self.counts["successful_requests"] += 1
                    return result
                finally:
                    self.next_request = monotonic() + 1.0
                    event.update(self.response_metadata)
                    event["latency_ms_including_backoff"] = round((perf_counter() - started) * 1000, 2)
                    self.record(event)
