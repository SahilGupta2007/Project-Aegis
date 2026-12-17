"""Opt-in Wikidata diagnostics. Never imported by production verdict aggregation."""

from __future__ import annotations

import asyncio
import copy
import re
import unicodedata
from collections import Counter, OrderedDict
from dataclasses import asdict, dataclass
from datetime import date
from time import monotonic, perf_counter

from pydantic import Field, model_validator

from app.providers import ProviderError, retry_after_seconds
from app.schemas import StrictModel
from app.text import coverage

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
PROPERTIES = {"P50": "author", "P36": "capital", "P1619": "date of official opening"}
POLICY_VERSION = "wikidata-v1-open-world"
QID = re.compile(r"Q[1-9]\d*\Z")


@dataclass(frozen=True)
class ParsedClaim:
    subject: str
    property_id: str
    value: str
    negated: bool = False
    year: int | None = None
    uncertain: str | None = None


def parse_claim(text: str) -> ParsedClaim | None:
    if text.strip().endswith("?"):
        return None
    text = text.strip().rstrip(".").strip()
    uncertain = bool(re.search(r"\b(may|might|could|probably|possibly|approximately|perhaps)\b", text, re.I))
    match = re.fullmatch(r"(.+?) (?:was|is) (not )?written by (.+)", text, re.I)
    if match:
        subject, negation, value = match.groups()
        return ParsedClaim(
            subject, "P50", value, bool(negation), uncertain="hedged_claim" if uncertain else None
        )
    match = re.fullmatch(r"(.+?) (wrote|did not write) (.+)", text, re.I)
    if match:
        author, verb, work = match.groups()
        return ParsedClaim(
            work,
            "P50",
            author,
            verb.lower() == "did not write",
            uncertain="hedged_claim" if uncertain else None,
        )
    match = re.fullmatch(r"(.+?) (is|was) (not )?(?:the |a )?capital of (.+?)(?: in (\d{4}))?", text, re.I)
    if match:
        city, tense, negation, territory, year = match.groups()
        reason = (
            "hedged_claim"
            if uncertain
            else "past_without_year"
            if tense.lower() == "was" and not year
            else None
        )
        return ParsedClaim(territory, "P36", city, bool(negation), int(year) if year else None, reason)
    match = re.fullmatch(
        r"(.+?) (?:was )?(?:officially )?(opened|did not open) (?:in|on) (\d{4}(?:-\d{2}-\d{2})?)", text, re.I
    )
    if match:
        subject, verb, value = match.groups()
        if len(value) > 4:
            try:
                date.fromisoformat(value)
            except ValueError:
                return None
        return ParsedClaim(
            subject,
            "P1619",
            value,
            verb.lower() == "did not open",
            uncertain="hedged_claim" if uncertain else None,
        )
    return None


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().strip()
    text = re.sub(r"^the\s+", "", text)
    return " ".join(re.findall(r"\w+", text))


def disambiguated_claim(parsed: ParsedClaim, kind: str, qid: str) -> str:
    subject, value = parsed.subject, parsed.value
    if kind == "subject":
        subject = re.sub(r" \[Q\d+\]$", "", subject) + f" [{qid}]"
    else:
        value = re.sub(r" \[Q\d+\]$", "", value) + f" [{qid}]"
    negation = " not" if parsed.negated else ""
    if parsed.property_id == "P50":
        return f"{subject} was{negation} written by {value}."
    if parsed.property_id == "P36":
        year = f" in {parsed.year}" if parsed.year is not None else ""
        return f"{value} is{negation} a capital of {subject}{year}."
    return f"{subject} {'did not open' if parsed.negated else 'opened'} in {value}."


class WikidataProvider:
    """Fixed read-only host, serialized requests, TTL/LRU cache and provider-directed cooldown."""

    def __init__(self, transport, *, interactive: bool = False):
        self.http = transport
        self.interactive = interactive
        self.lock = asyncio.Lock()
        self.cache: OrderedDict[str, tuple[float, dict]] = OrderedDict()
        self.next_request = 0.0
        self.cooldown = 0.0
        self.counts: Counter = Counter()

    async def request(self, **params) -> dict:
        key = repr(sorted(params.items()))
        async with self.lock:
            cached = self.cache.get(key)
            if cached and monotonic() - cached[0] < 3600:
                self.counts["cache_hits"] += 1
                self.cache.move_to_end(key)
                return copy.deepcopy(cached[1])
            if monotonic() < self.cooldown:
                raise ProviderError("wikidata", "rate_limit_cooldown")
            await asyncio.sleep(max(0, self.next_request - monotonic()))
            self.counts["requests"] += 1
            try:
                result = await self.http.json(
                    "wikidata",
                    "GET",
                    WIKIDATA_API,
                    # MediaWiki permits interactive reads without maxlag; batch jobs retain maxlag=5.
                    params={"format": "json", **({} if self.interactive else {"maxlag": 5}), **params},
                    headers={
                        "User-Agent": self.http.settings.wikimedia_user_agent,
                        "Accept": "application/json",
                    },
                    timeout=self.http.settings.evidence_timeout_seconds,
                )
                if not isinstance(result, dict):
                    raise ProviderError("wikidata", "invalid_response")
                if "error" in result:
                    code = result["error"].get("code", "api_error")
                    self.counts[f"api_{code}"] += 1
                    headers = self.http.last_rate_limit_metadata.get("wikidata", {})
                    raise ProviderError(
                        "wikidata",
                        "rate_limited" if code in {"maxlag", "ratelimited"} else "api_error",
                        retry_after_seconds=retry_after_seconds(headers.get("retry-after")),
                        rate_limit_metadata=headers,
                    )
            except ProviderError as exc:
                self.counts[exc.code] += 1
                if exc.code == "rate_limited":
                    self.cooldown = monotonic() + max(1, exc.retry_after_seconds or 60)
                raise
            finally:
                self.next_request = monotonic() + 0.25
            self.cache[key] = (monotonic(), result)
            self.cache.move_to_end(key)
            while len(self.cache) > 256:
                self.cache.popitem(last=False)
            return copy.deepcopy(result)

    async def statements(self, qid: str, prop: str) -> list[dict]:
        if not QID.fullmatch(qid) or prop not in PROPERTIES:
            raise ValueError("Invalid internal entity/property identifier")
        result = await self.request(action="wbgetclaims", entity=qid, property=prop)
        claims = result.get("claims")
        if not isinstance(claims, dict) or not isinstance(claims.get(prop, []), list):
            raise ProviderError("wikidata", "invalid_statements")
        return claims.get(prop, [])

    async def resolve(self, name: str, prop: str | None = None) -> tuple[dict | None, list[dict]]:
        if normalized(name) in {"it", "he", "she", "they", "this", "that"}:
            return None, []
        explicit = re.fullmatch(r"(.+?) \[(Q[1-9]\d*)\]", name)
        if explicit:
            name, qid = explicit.groups()
            ids = [qid]
        else:
            result = await self.request(
                action="wbsearchentities",
                search=re.sub(r"^the\s+", "", name, flags=re.I),
                language="en",
                uselang="en",
                type="item",
                limit=10,
            )
            search = result.get("search")
            if not isinstance(search, list):
                raise ProviderError("wikidata", "invalid_search")
            ids = [
                item.get("id")
                for item in search
                if isinstance(item, dict) and QID.fullmatch(str(item.get("id", "")))
            ]
        if not ids:
            return None, []
        data = await self.request(
            action="wbgetentities",
            ids="|".join(ids),
            props="labels|aliases|descriptions",
            languages="en",
            languagefallback=0,
        )
        entities = data.get("entities")
        if not isinstance(entities, dict):
            raise ProviderError("wikidata", "invalid_entities")
        exact = []
        for qid in ids:
            item = entities.get(qid, {})
            label = item.get("labels", {}).get("en", {}).get("value", "")
            aliases = [a.get("value", "") for a in item.get("aliases", {}).get("en", [])]
            if normalized(name) in {normalized(v) for v in [label, *aliases] if v}:
                exact.append(
                    {
                        "qid": qid,
                        "label": label,
                        "description": item.get("descriptions", {}).get("en", {}).get("value", ""),
                        "url": f"https://www.wikidata.org/wiki/{qid}",
                    }
                )
        if len(exact) == 1:
            return exact[0], exact
        # Relation availability disambiguates works from adaptations, never using the claimed answer.
        if prop and 1 < len(exact) <= 4:
            eligible = [
                item
                for item in exact
                if any(s.get("rank") != "deprecated" for s in await self.statements(item["qid"], prop))
            ]
            if len(eligible) == 1:
                return eligible[0], exact
        return None, exact


def time_parts(snak: dict) -> tuple[int, int, int, int] | None:
    value = (snak.get("datavalue") or {}).get("value")
    if snak.get("snaktype") != "value" or not isinstance(value, dict):
        return None
    match = re.fullmatch(r"\+(\d{4,})-(\d{2})-(\d{2})T00:00:00Z", str(value.get("time")))
    if (
        not match
        or value.get("precision", 0) < 9
        or value.get("before", 0)
        or value.get("after", 0)
        or not str(value.get("calendarmodel", "")).endswith("/Q1985727")
    ):
        return None
    return (*map(int, match.groups()), value["precision"])


def applicability(statement: dict, parsed: ParsedClaim, today: date) -> str:
    qualifiers = statement.get("qualifiers", {})
    if not isinstance(qualifiers, dict) or set(qualifiers) - {"P580", "P582", "P585", "P1545"}:
        return "unsupported_qualifier"
    if parsed.property_id != "P36" and set(qualifiers) - {"P1545"}:
        return "qualified_relation"
    if (
        parsed.property_id == "P36"
        and parsed.year is not None
        and not set(qualifiers) & {"P580", "P582", "P585"}
    ):
        return "historical_scope_not_established"
    for prop, values in qualifiers.items():
        if prop == "P1545":
            continue
        if len(values) != 1 or not (parts := time_parts(values[0])):
            return "uncertain_time"
        year, month, day, precision = parts
        # Year-only historical requests cannot decide an interval changing within that year.
        if parsed.year is not None:
            if prop == "P580" and (parsed.year < year or parsed.year == year and precision > 9):
                return "outside_or_boundary_time"
            if prop == "P582" and parsed.year >= year:
                return "outside_or_boundary_time"
            if prop == "P585" and parsed.year != year:
                return "outside_or_boundary_time"
        else:
            if prop == "P585":
                return "point_in_time_requires_context"
            bound = (year, month or 1, day or 1)
            now = (today.year, today.month, today.day)
            if prop == "P580" and bound > now or prop == "P582" and bound <= now:
                return "outside_time"
    return "applicable"


class StructuredVerifier:
    def __init__(self, provider: WikidataProvider):
        self.provider = provider

    async def verify(self, claim: str) -> dict:
        start = perf_counter()
        parsed = parse_claim(claim)
        result = {
            "claim": claim,
            "policy_version": POLICY_VERSION,
            "production_decision_authority": False,
            "status": "STRUCTURED_UNSUPPORTED_RELATION",
            "parsed": asdict(parsed) if parsed else None,
            "subject": None,
            "object": None,
            "statements": [],
            "candidates": {},
            "reason": "No unambiguous supported relation pattern.",
            "has_statement_reference": False,
        }
        try:
            if parsed:
                result["status"] = "STRUCTURED_INSUFFICIENT"
                if parsed.uncertain:
                    result["reason"] = parsed.uncertain
                else:
                    await self._evaluate(parsed, result)
        except ProviderError as exc:
            result.update(
                status="STRUCTURED_ERROR",
                reason=f"wikidata: {exc.code}",
                retry_after_seconds=exc.retry_after_seconds,
                rate_limit_metadata=exc.rate_limit_metadata,
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            result.update(status="STRUCTURED_ERROR", reason="wikidata: invalid_statement_schema")
        if parsed:
            for kind, candidates in result["candidates"].items():
                for candidate in candidates:
                    candidate["claim"] = disambiguated_claim(parsed, kind, candidate["qid"])
        result["latency_ms"] = round((perf_counter() - start) * 1000, 2)
        return result

    async def _evaluate(self, parsed: ParsedClaim, result: dict) -> None:
        subject, candidates = await self.provider.resolve(parsed.subject, parsed.property_id)
        result["candidates"]["subject"] = candidates
        if not subject:
            result["reason"] = "Subject unresolved or ambiguous; no fuzzy entity choice was made."
            return
        result["subject"] = subject
        obj = None
        if parsed.property_id != "P1619":
            obj, candidates = await self.provider.resolve(parsed.value)
            result["candidates"]["object"] = candidates
            if not obj:
                result["reason"] = "Object unresolved or ambiguous."
                return
            result["object"] = obj
        else:
            result["object"] = {
                "value": parsed.value,
                "precision": "year" if len(parsed.value) == 4 else "day",
            }
        statements = await self.provider.statements(subject["qid"], parsed.property_id)
        current_preferred = (
            parsed.property_id == "P36"
            and parsed.year is None
            and any(
                s.get("rank") == "preferred" and applicability(s, parsed, date.today()) == "applicable"
                for s in statements
            )
        )
        matches, novalue, uncertain, active_values = [], [], False, set()
        for statement in statements:
            sid = statement.get("id")
            if not isinstance(sid, str) or "$" not in sid or sid.split("$", 1)[0].upper() != subject["qid"]:
                raise ValueError("Invalid statement identity")
            rank = statement.get("rank")
            if rank not in {"normal", "preferred", "deprecated"}:
                raise ValueError("Missing rank")
            applicability_reason = applicability(statement, parsed, date.today())
            snak = statement["mainsnak"]
            if current_preferred and rank == "normal" and snak.get("snaktype") == "value":
                applicability_reason = "nonpreferred_current"
            if snak.get("property") != parsed.property_id:
                raise ValueError("Property mismatch")
            refs = statement.get("references", [])
            row = {
                "id": sid,
                "rank": rank,
                "snaktype": snak.get("snaktype"),
                "value": (snak.get("datavalue") or {}).get("value"),
                "qualifiers": statement.get("qualifiers", {}),
                "references": refs,
                "has_reference": bool(refs),
                "applicability": applicability_reason,
                "source_url": f"https://www.wikidata.org/wiki/{subject['qid']}#{sid.replace('$', '-')}",
                "matches": False,
            }
            result["statements"].append(row)
            if rank == "deprecated" or applicability_reason in {
                "outside_time",
                "outside_or_boundary_time",
                "historical_scope_not_established",
                "nonpreferred_current",
            }:
                continue
            if applicability_reason != "applicable":
                uncertain = True
                continue
            if snak.get("snaktype") == "novalue":
                novalue.append(row)
                continue
            if snak.get("snaktype") != "value":
                uncertain = True
                continue
            if parsed.property_id == "P1619":
                parts = time_parts(snak)
                if not parts:
                    uncertain = True
                    continue
                year, month, day, precision = parts
                active_values.add(year)
                if len(parsed.value) > 4 and precision < 11:
                    uncertain = True
                    continue
                matched = (
                    str(year) == parsed.value
                    if len(parsed.value) == 4
                    else f"{year:04}-{month:02}-{day:02}" == parsed.value
                )
            else:
                value = row["value"]
                if not isinstance(value, dict) or not QID.fullmatch(str(value.get("id", ""))):
                    raise ValueError("Invalid item value")
                active_values.add(value["id"])
                matched = value["id"] == obj["qid"]
            row["matches"] = matched
            if matched:
                matches.append(row)
        result["has_statement_reference"] = any(row["has_reference"] for row in matches or novalue)
        if uncertain or novalue and active_values or parsed.property_id == "P1619" and len(active_values) > 1:
            result["reason"] = "Unknown, qualified, or conflicting statements require review."
        elif matches:
            result["status"] = "STRUCTURED_CONTRADICTED" if parsed.negated else "STRUCTURED_SUPPORTED"
            result["reason"] = (
                "An applicable exact property/value statement contradicts the negated claim."
                if parsed.negated
                else "An applicable Wikidata statement matches the exact entity IDs or opening date precision."
            )
        elif novalue:
            result["status"] = "STRUCTURED_SUPPORTED" if parsed.negated else "STRUCTURED_CONTRADICTED"
            result["reason"] = "An applicable explicit no-value statement addresses this property."
        else:
            result["reason"] = (
                "Required property/value not established. Other listed values are not a closed-world proof of contradiction."
            )


class StructuredInspectionRequest(StrictModel):
    prompt: str = Field(default="", max_length=6000)
    claims: list[str] = Field(default_factory=list, max_length=12)
    use_nli_fallback: bool = False
    compare_nli: bool = False

    @model_validator(mode="after")
    def bounded_input(self):
        if bool(self.prompt.strip()) == bool(self.claims) or any(
            not 1 <= len(c.strip()) <= 600 for c in self.claims
        ):
            raise ValueError("Supply either one prompt or 1-12 nonempty claims of at most 600 characters")
        return self


class StructuredInspection:
    def __init__(self, verifier: StructuredVerifier, pipeline, local_nli=None):
        self.verifier, self.pipeline, self.local_nli = verifier, pipeline, local_nli

    async def inspect(self, payload: StructuredInspectionRequest, request_id: str) -> dict:
        start = perf_counter()
        before_counts = self.verifier.provider.counts.copy()
        answer, warning, mode = "", False, "provided_claims"
        claims = payload.claims
        if payload.prompt:
            generation, diagnostics = await self.pipeline.models.generate(payload.prompt)
            answer, mode = generation.answer, diagnostics.extraction_mode
            claims = [c.text for c in generation.claims if c.verifiable and c.claim_type == "factual"]
            _, coverage_warning = coverage(answer, claims, payload.prompt)
            warning = bool(
                coverage_warning
                or diagnostics.grounding_warning
                or diagnostics.extraction_failed
                or diagnostics.limited
                or diagnostics.discarded_claim_count
                or diagnostics.provider_error
            )
        results = []
        for claim in claims[: self.pipeline.settings.max_claims]:
            structured = await self.verifier.verify(claim)
            nli = None
            if warning:
                structured.update(
                    status="STRUCTURED_INSUFFICIENT", reason="Extraction uncertainty requires review."
                )
            if (
                self.local_nli
                and not warning
                and (
                    payload.compare_nli
                    or payload.use_nli_fallback
                    and structured["status"] not in {"STRUCTURED_SUPPORTED", "STRUCTURED_CONTRADICTED"}
                )
            ):
                try:
                    nli = await self.local_nli.inspect_predefined_claim(claim, request_id)
                except ProviderError as exc:
                    nli = {"provider_failures": [f"{exc.provider}: {exc.code}"], "claims": []}
            elif not self.local_nli and (payload.compare_nli or payload.use_nli_fallback):
                nli = {"provider_failures": ["local_nli: disabled"], "claims": []}
            results.append(
                {
                    "structured": structured,
                    "nli": nli,
                    "combined_status": combined_status(structured, nli),
                    "disagreement": disagreement(structured, nli),
                }
            )
        return {
            "request_id": request_id,
            "scope": "development_only_experiment",
            "production_decision_authority": False,
            "primary_response": answer,
            "extraction_mode": mode,
            "extraction_warning": warning,
            "claims": results,
            "provider_accounting": {
                k: v - before_counts[k]
                for k, v in self.verifier.provider.counts.items()
                if v != before_counts[k]
            },
            "latency_ms": round((perf_counter() - start) * 1000, 2),
        }


def disagreement(structured: dict, nli: dict | None) -> bool:
    left = structured["status"].removeprefix("STRUCTURED_")
    right = (nli or {}).get("claims", [{}])
    right = right[0].get("experimental_status") if right else None
    return left in {"SUPPORTED", "CONTRADICTED"} and right in {"SUPPORTED", "CONTRADICTED"} and left != right


def combined_status(structured: dict, nli: dict | None) -> str:
    if disagreement(structured, nli):
        return "EXPERIMENTAL_INSUFFICIENT_EVIDENCE"
    if structured["status"] in {"STRUCTURED_SUPPORTED", "STRUCTURED_CONTRADICTED"}:
        return structured["status"].replace("STRUCTURED_", "EXPERIMENTAL_")
    claims = (nli or {}).get("claims", [])
    return "EXPERIMENTAL_" + (claims[0]["experimental_status"] if claims else "INSUFFICIENT_EVIDENCE")
