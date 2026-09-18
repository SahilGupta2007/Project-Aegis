import re
from typing import Protocol
from urllib.parse import quote

from app.providers import ProviderError, Transport
from app.schemas import Evidence
from app.text import overlap, plain, sentences, tokens

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"


class EvidenceRetriever(Protocol):
    async def retrieve(self, claim: str) -> list[Evidence]: ...


def search_query(claim: str) -> str:
    # Remove claim-specific numbers so incorrect dates do not suppress the correct source.
    return " ".join(word for word in re.findall(r"[A-Za-z]+", claim) if word.lower() in tokens(claim))[:240]


def passages(text: str, claim: str) -> list[str]:
    chunks = [s[:1200] for s in sentences(text) if len(s.strip()) >= 20]
    return sorted(set(chunks), key=lambda s: overlap(claim, s), reverse=True)[:2]


class WikipediaRetriever:
    def __init__(self, transport: Transport) -> None:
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
                raise ValueError("MediaWiki error")
            hits = search.get("query", {}).get("search", [])[:3]
            if not hits:
                return []
            raw = await self.http.json(
                "wikipedia",
                "GET",
                WIKIPEDIA_API,
                params={
                    **common,
                    "pageids": "|".join(str(int(h["pageid"])) for h in hits),
                    "prop": "extracts",
                    "explaintext": 1,
                    "exchars": 6000,
                    "exlimit": 3,
                },
                **kwargs,
            )
            if "error" in raw:
                raise ValueError("MediaWiki error")
            result: list[Evidence] = []
            seen: set[str] = set()
            for page in raw.get("query", {}).get("pages", [])[:3]:
                title = plain(page["title"])[:300]
                for snippet in passages(plain(page.get("extract", "")[:18000]), claim):
                    if snippet.casefold() in seen:
                        continue
                    seen.add(snippet.casefold())
                    result.append(
                        Evidence(
                            source_name="Wikipedia",
                            title=title,
                            url="https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe=""),
                            snippet=snippet,
                            retrieval_score=overlap(claim, snippet),
                        )
                    )
            return sorted(result, key=lambda e: e.retrieval_score, reverse=True)[:6]
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ProviderError("wikipedia", "invalid_evidence_output") from exc


def context_evidence(context: str | None, claim: str) -> list[Evidence]:
    if not context:
        return []
    return [
        Evidence(
            source_name="User context",
            title="Unverified user-provided context",
            snippet=s,
            independent=False,
            retrieval_score=overlap(claim, s),
        )
        for s in passages(plain(context), claim)
    ]
