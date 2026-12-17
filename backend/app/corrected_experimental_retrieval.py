"""Baseline Wikipedia search and passage ranking with valid per-page TextExtracts calls."""

from urllib.parse import quote

from app.evidence import WIKIPEDIA_API, passages, search_query
from app.providers import ProviderError
from app.schemas import Evidence
from app.text import overlap, plain


class CorrectedExtractWikipediaRetriever:
    def __init__(self, transport):
        self.http = transport

    async def retrieve(self, claim: str) -> list[Evidence]:
        settings = self.http.settings
        common = {"format": "json", "formatversion": 2, "action": "query"}
        kwargs = {
            "timeout": settings.evidence_timeout_seconds,
            "headers": {"User-Agent": settings.wikimedia_user_agent, "Accept": "application/json"},
        }
        try:
            search = await self.http.json(
                "wikipedia",
                "GET",
                WIKIPEDIA_API,
                params={
                    **common,
                    "list": "search",
                    "srsearch": search_query(claim),
                    "srlimit": 3,
                    "srprop": "",
                },
                **kwargs,
            )
            if "error" in search:
                raise ValueError("MediaWiki search error")
            result, seen = [], set()
            for hit in search.get("query", {}).get("search", [])[:3]:
                # TextExtracts requires one page per request for full article content.
                raw = await self.http.json(
                    "wikipedia",
                    "GET",
                    WIKIPEDIA_API,
                    params={
                        **common,
                        "pageids": int(hit["pageid"]),
                        "prop": "extracts|pageprops|revisions",
                        "explaintext": 1,
                        "exlimit": 1,
                        "exsectionformat": "wiki",
                        "redirects": 1,
                        "rvprop": "ids|timestamp",
                    },
                    **kwargs,
                )
                if "error" in raw:
                    raise ValueError("MediaWiki extract error")
                for page in raw.get("query", {}).get("pages", [])[:1]:
                    title = plain(page["title"])[:300]
                    for snippet in passages(plain(page.get("extract", "")[:18000]), claim):
                        if snippet.casefold() in seen:
                            continue
                        seen.add(snippet.casefold())
                        result.append(
                            Evidence(
                                source_name="Wikipedia",
                                title=title,
                                url="https://en.wikipedia.org/wiki/"
                                + quote(title.replace(" ", "_"), safe=""),
                                snippet=snippet,
                                retrieval_score=overlap(claim, snippet),
                            )
                        )
            return sorted(result, key=lambda row: row.retrieval_score, reverse=True)[:6]
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ProviderError("wikipedia", "invalid_experimental_evidence_output") from exc
