"""Opt-in Wikipedia retrieval for local-NLI research; production retrieval is untouched."""

import hashlib
import re
from urllib.parse import quote

from app.evidence import WIKIPEDIA_API, search_query
from app.providers import ProviderError
from app.schemas import Evidence
from app.text import overlap, tokens

STRATEGY = "candidate_v1"
MAX_ARTICLE_CHARS = 60000
MAX_CANDIDATES = 24
NAME = re.compile(r"\b[A-Z][A-Za-z'-]*(?:\s+(?:(?:of|the|and)\s+)?(?:[A-Z][A-Za-z0-9'-]*|\d+))*")
IGNORED_NAMES = {"The", "No", "A", "An", "All", "It", "This", "Humans"}
RELATIONS = {
    "opened": "open",
    "opening": "open",
    "inaugurated": "open",
    "inauguration": "open",
    "discovered": "discover",
    "discovery": "discover",
    "discovering": "discover",
    "wrote": "author",
    "written": "author",
    "novel": "author",
    "author": "author",
    "born": "birth",
    "birth": "birth",
    "launched": "launch",
    "launch": "launch",
    "ended": "end",
    "ending": "end",
    "end": "end",
    "surrender": "end",
    "surrendered": "end",
    "walked": "visit",
    "visited": "visit",
    "crewed": "visit",
    "manned": "visit",
    "occurred": "occur",
    "happened": "occur",
    "fought": "occur",
    "three": "3",
    "eight": "8",
    "hearts": "heart",
    "octopuses": "octopus",
    "landlocked": "coastline",
    "coastal": "coastline",
    "coast": "coastline",
}
RELATION_STOP = set(
    "no not never ever yet all human humans exactly probably may might will could would because took place".split()
)


def normalized_words(text: str) -> set[str]:
    return {RELATIONS.get(word, word) for word in tokens(text)}


def entity_phrases(claim: str) -> list[str]:
    result = []
    for match in NAME.finditer(claim):
        name = re.sub(r"^(?:The|A|An|No|All)\s+", "", match.group())
        if name not in IGNORED_NAMES and name not in result:
            result.append(name)
    return result


def queries(claim: str) -> list[str]:
    names = entity_phrases(claim)
    options = [search_query(claim)]
    if names:
        options.append('"' + names[0].replace('"', "") + '"')
    return list(dict.fromkeys(q[:240] for q in options if q))[:2]


def subject_words(claim: str) -> set[str]:
    names = entity_phrases(claim)
    return normalized_words(names[0]) if names else set()


def relation_words(claim: str) -> set[str]:
    entities = normalized_words(" ".join(entity_phrases(claim)))
    return {word for word in normalized_words(claim) - entities - RELATION_STOP if not word[0].isdigit()}


class RetrievedEvidence(Evidence):
    evidence_id: str
    section: str
    revision_id: int | None = None
    source_start: int
    source_end: int
    selection_reason: str = "bounded_article_candidate"


def article_passages(page: dict, claim: str) -> list[RetrievedEvidence]:
    """Exact contiguous extract spans. Never prepend a title or rewrite a pronoun."""
    text = page.get("extract", "")
    if not isinstance(text, str):
        raise ValueError("Invalid extract")
    title = page["title"]
    page_id = page["pageid"]
    revision_id = (page.get("revisions") or [{}])[0].get("revid")
    sections, section = [], "Lead"
    limit = text.rfind("\n", 0, MAX_ARTICLE_CHARS) if len(text) > MAX_ARTICLE_CHARS else len(text)
    for match in re.finditer(r"^.*$", text[: max(0, limit)], re.M):
        line = match.group()
        if re.fullmatch(r"==+\s*.*?\s*==+", line.strip()):
            section = line.strip().strip("=").strip()
            if section.casefold() in {"references", "external links", "further reading", "bibliography"}:
                break
            continue
        if not line.strip():
            continue
        start = match.start()
        # shortcut: English abbreviations only; preserve diagnostics when broader segmentation is needed.
        boundaries = [0]
        for boundary in re.finditer(r"(?<=[.!?])\s+(?=[A-Z\"“])", line):
            prefix = line[: boundary.start()]
            if re.search(r"\b(?:Dr|Mr|Mrs|Ms|Prof|St|Jr|Sr|vs|etc|[A-Z])\.$", prefix):
                continue
            boundaries.append(boundary.end())
        boundaries.append(len(line))
        for left, right in zip(boundaries, boundaries[1:], strict=False):
            fragment = line[left:right]
            offset = len(fragment) - len(fragment.lstrip())
            span = (start + left + offset, start + right - (len(fragment) - len(fragment.rstrip())))
            if span[1] - span[0] >= 20:
                sections.append((span[0], span[1], section))
    output = []
    subject = subject_words(claim)
    for index, (start, end, section) in enumerate(sections):
        snippet = text[start:end]
        if re.match(r"^(?:He|His|She|Her|It|Its|They|Their|This|That|These|Those)\b", snippet):
            # Include only adjacent text from the same section until an antecedent may be available.
            for previous in range(index - 1, max(-1, index - 4), -1):
                left, _, previous_section = sections[previous]
                if previous_section != section or end - left > 1100:
                    break
                start = left
                if subject and subject <= normalized_words(text[start:end]):
                    break
            snippet = text[start:end]
        if len(snippet) > 1100:
            continue  # No arbitrary character truncation or invented complete sentence.
        identity = f"{page_id}:{revision_id}:{start}:{end}"
        output.append(
            RetrievedEvidence(
                source_name="Wikipedia",
                title=title,
                url="https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe=""),
                snippet=snippet,
                retrieval_score=overlap(claim, snippet),
                evidence_id=hashlib.sha256(identity.encode()).hexdigest()[:20],
                section=section,
                revision_id=revision_id,
                source_start=start,
                source_end=end,
            )
        )
    unique = {row.snippet: row for row in output}
    relations = relation_words(claim)
    return sorted(
        unique.values(),
        key=lambda row: (
            -len(relations & normalized_words(row.snippet)),
            -overlap(claim, row.snippet),
            row.source_start,
        ),
    )[:12]


class ExperimentalWikipediaRetriever:
    def __init__(self, transport):
        self.http = transport

    async def retrieve(self, claim: str) -> tuple[list[RetrievedEvidence], dict]:
        settings = self.http.settings
        options = queries(claim)
        trace = {"strategy": STRATEGY, "queries": options, "search_results": [], "pages": [], "warnings": []}
        common = {"format": "json", "formatversion": 2, "action": "query"}
        kwargs = {
            "timeout": settings.evidence_timeout_seconds,
            "headers": {"User-Agent": settings.wikimedia_user_agent, "Accept": "application/json"},
        }
        try:
            hits = {}
            for query in options:
                result = await self.http.json(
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
                if "error" in result:
                    raise ValueError("Search API error")
                rows = result.get("query", {}).get("search", [])[:3]
                trace["search_results"].append({"query": query, "titles": [row["title"] for row in rows]})
                for row in rows:
                    hits.setdefault(int(row["pageid"]), row)
            subject = subject_words(claim)
            ordered = sorted(
                hits.values(),
                key=lambda row: (
                    not (bool(subject) and normalized_words(row["title"]) == subject),
                    -overlap(claim, row["title"]),
                    list(hits).index(int(row["pageid"])),
                ),
            )[:2]
            evidence = []
            for hit in ordered:
                # TextExtracts permits exactly one full article per request. Omit exchars entirely.
                result = await self.http.json(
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
                if "error" in result:
                    raise ValueError("Extract API error")
                if result.get("warnings"):
                    trace["warnings"].append(result["warnings"])
                for page in result.get("query", {}).get("pages", []):
                    disambiguation = "disambiguation" in page.get("pageprops", {})
                    trace["pages"].append(
                        {
                            "title": page["title"],
                            "pageid": page.get("pageid"),
                            "extract_chars": len(page.get("extract", "")),
                            "disambiguation": disambiguation,
                            "bounded_article": len(page.get("extract", "")) > MAX_ARTICLE_CHARS,
                            "redirects": result.get("query", {}).get("redirects", []),
                        }
                    )
                    if not disambiguation and not page.get("missing"):
                        evidence.extend(article_passages(page, claim))
            return list({e.snippet: e for e in evidence}.values())[:MAX_CANDIDATES], trace
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ProviderError("wikipedia", "invalid_experimental_evidence_output") from exc


def select_evidence(claim: str, candidates: list[Evidence], limit: int) -> tuple[list[Evidence], list[dict]]:
    """Subject and relation coverage first; BGE breaks ties. Dates never exclude a passage."""
    subject, relations = subject_words(claim), relation_words(claim)
    accepted, diagnostics = [], []
    compound = bool(re.search(r"\band\b|\bbecause\b|;", claim, re.I))
    for evidence in candidates:
        source_words = normalized_words(evidence.snippet)
        anchored = not subject or subject <= normalized_words(evidence.title + " " + evidence.snippet)
        matched = relations & source_words
        reason = (
            "subject_mismatch"
            if not anchored
            else "relation_missing"
            if relations and not matched
            else "incomplete_compound_relation"
            if compound and relations - source_words
            else "subject_relation_then_embedding"
        )
        diagnostic = {
            **evidence.model_dump(),
            "reason": reason,
            "relation_coverage": len(matched) / len(relations) if relations else 1.0,
            "embedding_similarity": evidence.retrieval_score,
        }
        diagnostics.append(diagnostic)
        if reason == "subject_relation_then_embedding":
            accepted.append((diagnostic["relation_coverage"], evidence))
    accepted.sort(key=lambda pair: (-pair[0], -pair[1].retrieval_score, pair[1].snippet))
    selected = [e for _, e in accepted[:limit]]
    for item in diagnostics:
        item["selected"] = any(item["snippet"] == e.snippet for e in selected)
        if item["reason"] == "subject_relation_then_embedding" and not item["selected"]:
            item["reason"] = "lower_rank_within_evidence_budget"
    return selected, diagnostics
