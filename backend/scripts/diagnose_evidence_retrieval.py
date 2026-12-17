"""Capture the unchanged retriever's public Wikipedia responses before changing candidates."""

import asyncio

import httpx

from app.config import Settings
from app.evidence import WIKIPEDIA_API, WikipediaRetriever, passages, search_query
from benchmarks.cache import BenchmarkCache
from benchmarks.retrieval_validation import (
    CACHE,
    ORIGINAL_CLAIMS,
    RESULTS,
    CachedTransport,
    digest,
    write_json,
)


async def main():
    settings = Settings()
    cache = BenchmarkCache(CACHE)
    rows = []
    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            transport = CachedTransport(client, settings, cache)
            retriever = WikipediaRetriever(transport)
            for claim in ORIGINAL_CLAIMS:
                marker = len(transport.events)
                found = await retriever.retrieve(claim)
                events = transport.events[marker:]
                search = cache.get(digest(["GET", WIKIPEDIA_API, events[0]["params"]]))
                extracts = (
                    cache.get(digest(["GET", WIKIPEDIA_API, events[1]["params"]])) if len(events) > 1 else {}
                )
                rows.append(
                    {
                        "claim": claim,
                        "query": search_query(claim),
                        "search_hits": search.get("query", {}).get("search", []),
                        "warnings": extracts.get("warnings"),
                        "pages": [
                            {
                                "title": page["title"],
                                "extract_length": len(page.get("extract", "")),
                                "extract": page.get("extract", ""),
                                "passages": passages(page.get("extract", ""), claim),
                            }
                            for page in extracts.get("query", {}).get("pages", [])
                        ],
                        "candidates": [e.model_dump() for e in found],
                    }
                )
                write_json(
                    RESULTS / "baseline_diagnosis.json", {"cases": rows, "accounting": dict(transport.counts)}
                )
                print(claim, "candidates=", len(found), flush=True)
    finally:
        cache.close()


if __name__ == "__main__":
    asyncio.run(main())
