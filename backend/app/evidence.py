import re
from typing import Protocol
from urllib.parse import quote

from app.providers import ProviderError, Transport
from app.schemas import Evidence
from app.temporal_roles import incumbent_passage, present_role, temporal_mismatch
from app.text import overlap, plain, sentences, tokens

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
SUBJECT_BOUNDARY = re.compile(
    r"\b(?:is|are|was|were|has|have|had|can|could|may|might|will|would|"
    r"generates?|produces?|provides?|contains?|consists?|converts?|uses?|"
    r"opens?|opened|began|ends?|ended|discovered|invented|wrote|lives?|occurs?)\b",
    re.I,
)


class EvidenceRetriever(Protocol):
    async def retrieve(self, claim: str) -> list[Evidence]: ...


def search_query(claim: str) -> str:
    # Remove claim-specific numbers so incorrect dates do not suppress the correct source.
    return " ".join(word for word in re.findall(r"[A-Za-z]+", claim) if word.lower() in tokens(claim))[:240]


def leading_subject(claim: str) -> str:
    """Use a short leading phrase only when a recognizable predicate follows it."""
    boundary = SUBJECT_BOUNDARY.search(claim)
    if not boundary:
        return ""
    phrase = re.sub(r"^(?:the|a|an)\s+", "", claim[: boundary.start()].strip(), flags=re.I)
    if not re.fullmatch(r"[\w'-]+(?:\s+[\w'-]+){0,5}", phrase) or not tokens(phrase):
        return ""
    return phrase if len(phrase) <= 100 else ""


def article_key(title: str) -> str:
    return " ".join(title.replace("_", " ").split()).casefold()


def diverse_passages(ranked: list[Evidence], limit: int) -> list[Evidence]:
    """Choose the best passage from each article, then backfill in rank order."""
    first, remaining = [], []
    seen = set()
    for item in ranked:
        key = article_key(item.title)
        if item.source_name != "Wikipedia" or key in seen:
            remaining.append(item)
        else:
            seen.add(key)
            first.append(item)
    return (first + remaining)[:limit]


def passages(text: str, claim: str, *, title: str | None = None) -> list[str]:
    chunks = [s[:1200] for s in sentences(text) if len(s.strip()) >= 20]
    role = present_role(claim) if title else None
    return sorted(
        dict.fromkeys(chunks),
        key=lambda s: (
            incumbent_passage(role, s, title or ""),
            bool(role and temporal_mismatch(role, s, title or "")),
            overlap(claim, s),
        ),
        reverse=True,
    )[:2]


class WikipediaRetriever:
    def __init__(self, transport: Transport, *, subject_aware: bool = False) -> None:
        self.http = transport
        self.subject_aware = subject_aware

    async def retrieve(self, claim: str) -> list[Evidence]:
        settings = self.http.settings
        common = {"format": "json", "formatversion": 2, "action": "query"}
        kwargs = {
            "timeout": settings.evidence_timeout_seconds,
            "headers": {"User-Agent": settings.wikimedia_user_agent, "Accept": "application/json"},
        }

        async def find(query: str) -> list[dict]:
            search = await self.http.json(
                "wikipedia",
                "GET",
                WIKIPEDIA_API,
                params={
                    **common,
                    "list": "search",
                    "srsearch": query,
                    "srlimit": 3,
                    "srprop": "",
                },
                **kwargs,
            )
            if "error" in search:
                raise ValueError("MediaWiki error")
            return search.get("query", {}).get("search", [])[:3]

        try:
            query = search_query(claim)
            hits = await find(query)
            if self.subject_aware:
                subject = article_key(leading_subject(claim))
                if (
                    subject
                    and subject != article_key(query)
                    and not any(article_key(hit.get("title", "")) == subject for hit in hits)
                ):
                    focused = await find(subject)
                    # Reserve room for an exact title hit. Keep full-query results ahead of fuzzy matches.
                    exact = [hit for hit in focused if article_key(hit.get("title", "")) == subject]
                    hits = exact + hits + focused
                role = present_role(claim)
                if role and role.office_title:
                    office_key = article_key(role.office_title)
                    exact_office = [hit for hit in hits if article_key(hit.get("title", "")) == office_key]
                    if not exact_office and office_key not in {article_key(query), subject}:
                        office_hits = await find(role.office_title)
                        exact_office = [
                            hit for hit in office_hits if article_key(hit.get("title", "")) == office_key
                        ]
                        if not exact_office:
                            exact_office = office_hits[:1]
                    hits = exact_office + hits
                unique, titles, ids = [], set(), set()
                for hit in hits:
                    page_id = int(hit["pageid"])
                    title_key = article_key(hit.get("title", ""))
                    if page_id in ids or (title_key and title_key in titles):
                        continue
                    ids.add(page_id)
                    titles.add(title_key)
                    unique.append(hit)
                    if len(unique) == 3:
                        break
                hits = unique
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
                    **({"exintro": 1, "exchars": 1200} if self.subject_aware else {"exchars": 6000}),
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
                for snippet in passages(
                    plain(page.get("extract", "")[:18000]), claim, title=title if self.subject_aware else None
                ):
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
