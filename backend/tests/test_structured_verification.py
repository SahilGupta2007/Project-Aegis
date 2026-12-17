import copy
from collections import Counter
from datetime import date
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.providers import Transport
from app.structured_verification import (
    ParsedClaim,
    StructuredInspection,
    StructuredInspectionRequest,
    StructuredVerifier,
    WikidataProvider,
    applicability,
    combined_status,
    disagreement,
    disambiguated_claim,
    parse_claim,
)
from scripts.run_structured_verification import latest_attempts, metrics, summarize


def time_snak(year=1973, precision=9):
    return {
        "snaktype": "value",
        "datavalue": {
            "value": {
                "time": f"+{year}-01-01T00:00:00Z",
                "precision": precision,
                "calendarmodel": "http://www.wikidata.org/entity/Q1985727",
                "before": 0,
                "after": 0,
            }
        },
    }


def statement(prop="P50", value="Q2", **changes):
    snak = {"property": prop, "snaktype": "value", "datavalue": {"value": {"id": value}}}
    if prop == "P1619":
        snak = {"property": prop, **time_snak(int(value))}
    return {"id": "Q1$test", "rank": "normal", "mainsnak": snak, "references": [], **changes}


class Data:
    def __init__(self, rows):
        self.rows, self.counts = rows, Counter()

    async def resolve(self, name, prop=None):
        qid = "Q1" if prop else "Q2"
        result = {"qid": qid, "label": name, "url": f"https://www.wikidata.org/wiki/{qid}"}
        return result, [result]

    async def statements(self, qid, prop):
        return copy.deepcopy(self.rows)


@pytest.mark.parametrize(
    "text,prop,subject,value,negated",
    [
        ("Jane Austen wrote Pride and Prejudice.", "P50", "Pride and Prejudice", "Jane Austen", False),
        (
            "Pride and Prejudice was not written by Jane Austen.",
            "P50",
            "Pride and Prejudice",
            "Jane Austen",
            True,
        ),
        ("Canberra is the capital of Australia.", "P36", "Australia", "Canberra", False),
        ("Tokyo is not the capital of Japan.", "P36", "Japan", "Tokyo", True),
        ("The Eiffel Tower opened in 1889.", "P1619", "The Eiffel Tower", "1889", False),
    ],
)
def test_parser(text, prop, subject, value, negated):
    result = parse_claim(text)
    assert (result.property_id, result.subject, result.value, result.negated) == (
        prop,
        subject,
        value,
        negated,
    )


@pytest.mark.parametrize(
    "text",
    [
        "Who wrote Hamlet?",
        "Water boils.",
        "X was built in 1889.",
        "X was completed in 1889.",
        "X is the national capital of Y.",
    ],
)
def test_unsupported_mapping_is_not_invented(text):
    assert parse_claim(text) is None


async def test_exact_entity_match_and_references():
    refs = [
        {"snaks": {"P854": [{"snaktype": "value", "datavalue": {"value": "https://example.org/reference"}}]}}
    ]
    result = await StructuredVerifier(Data([statement(references=refs)])).verify(
        "Work was written by Author."
    )
    assert result["status"] == "STRUCTURED_SUPPORTED"
    assert result["statements"][0]["id"] == "Q1$test"
    assert result["has_statement_reference"] is True
    assert result["production_decision_authority"] is False


async def test_legacy_lowercase_statement_entity_id_is_valid():
    result = await StructuredVerifier(Data([statement(id="q1$legacy-guid")])).verify(
        "Work was written by Author."
    )
    assert result["status"] == "STRUCTURED_SUPPORTED"
    assert result["statements"][0]["id"] == "q1$legacy-guid"


@pytest.mark.parametrize(
    "prop,claim", [("P50", "Work was written by Author."), ("P36", "City is the capital of Country.")]
)
async def test_other_value_is_not_closed_world_contradiction(prop, claim):
    result = await StructuredVerifier(Data([statement(prop, "Q3")])).verify(claim)
    assert result["status"] == "STRUCTURED_INSUFFICIENT"
    assert "closed-world" in result["reason"]


async def test_negation_can_be_explicitly_contradicted_and_multiple_authors_allowed():
    verifier = StructuredVerifier(Data([statement(), statement(value="Q3")]))
    assert (await verifier.verify("Work was not written by Author."))["status"] == "STRUCTURED_CONTRADICTED"
    assert (await verifier.verify("Work was written by Author."))["status"] == "STRUCTURED_SUPPORTED"


async def test_missing_unknown_deprecated_and_conflicting_novalue_abstain():
    novalue = statement(mainsnak={"property": "P50", "snaktype": "novalue"})
    unknown = statement(mainsnak={"property": "P50", "snaktype": "somevalue"})
    for rows in ([], [unknown], [statement(rank="deprecated")], [novalue, statement()]):
        assert (await StructuredVerifier(Data(rows)).verify("Work was written by Author."))[
            "status"
        ] == "STRUCTURED_INSUFFICIENT"
    assert (await StructuredVerifier(Data([novalue])).verify("Work was written by Author."))[
        "status"
    ] == "STRUCTURED_CONTRADICTED"


async def test_only_official_opening_property_and_precision():
    verifier = StructuredVerifier(Data([statement("P1619", "1973")]))
    assert (await verifier.verify("Building opened in 1973."))["status"] == "STRUCTURED_SUPPORTED"
    assert (await verifier.verify("Building opened in 1983."))["status"] == "STRUCTURED_INSUFFICIENT"
    assert (await verifier.verify("Building opened on 1973-01-01."))["status"] == "STRUCTURED_INSUFFICIENT"
    coarse = statement("P1619", "1973")
    coarse["mainsnak"]["datavalue"]["value"]["precision"] = 8
    assert (await StructuredVerifier(Data([coarse])).verify("Building opened in 1973."))[
        "status"
    ] == "STRUCTURED_INSUFFICIENT"


async def test_documented_interactive_mode_and_maxlag_retry_metadata():
    seen = []

    async def handler(request):
        seen.append(request.url.params.get("maxlag"))
        return httpx.Response(200, headers={"Retry-After": "5"}, json={"error": {"code": "maxlag"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        transport = Transport(client, Settings(_env_file=None))
        for interactive in (False, True):
            result = await StructuredVerifier(WikidataProvider(transport, interactive=interactive)).verify(
                "Work was written by Author."
            )
            assert result["status"] == "STRUCTURED_ERROR"
            assert result["retry_after_seconds"] == 5
        assert seen == ["5", None]


async def test_explicit_entity_selection_validates_label_not_just_qid():
    async def handler(request):
        assert request.url.params["action"] == "wbgetentities"
        return httpx.Response(200, json={"entities": {"Q1": {"labels": {"en": {"value": "Work"}}}}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = WikidataProvider(Transport(client, Settings(_env_file=None)))
        assert (await provider.resolve("Work [Q1]"))[0]["qid"] == "Q1"
        assert (await provider.resolve("Different Work [Q1]"))[0] is None
    original = ParsedClaim("Country", "P36", "City", True, 1950)
    linked = parse_claim(disambiguated_claim(original, "subject", "Q1"))
    assert linked.subject == "Country [Q1]" and linked.negated and linked.year == 1950


def test_evaluation_denominators_and_failed_attempt_resume():
    failed = {"id": "s01", "structured": {"status": "STRUCTURED_ERROR"}, "nli": {"provider_failures": []}}
    success = {
        **failed,
        "structured": {"status": "STRUCTURED_SUPPORTED"},
        "label": "SUPPORTED",
        "predicted": "SUPPORTED",
    }
    assert summarize([failed])["completed"] == 0
    assert summarize([failed])["metrics"] is None
    assert latest_attempts([failed, success]) == [success]
    with pytest.raises(ValueError, match="recomputed"):
        latest_attempts([success, success])
    report = metrics([success, {**success, "label": "CONTRADICTED"}], "predicted")
    assert report["denominator"] == 2 and report["supported_precision"] == 0.5
    assert report["contradicted_precision"] is None and report["false_supports"] == 1


def test_temporal_qualifiers_and_boundaries():
    row = statement("P36", qualifiers={"P580": [time_snak(1900)], "P582": [time_snak(1960)]})
    assert (
        applicability(row, ParsedClaim("Country", "P36", "City", year=1950), date(2026, 1, 1)) == "applicable"
    )
    assert applicability(row, ParsedClaim("Country", "P36", "City"), date(2026, 1, 1)) == "outside_time"
    assert (
        applicability(row, ParsedClaim("Country", "P36", "City", year=1960), date(2026, 1, 1)) != "applicable"
    )
    row["qualifiers"]["P459"] = []
    assert applicability(row, ParsedClaim("Country", "P36", "City"), date.today()) == "unsupported_qualifier"


async def test_preferred_current_capital_and_historical_scope():
    rows = [statement("P36", "Q3", rank="preferred"), statement("P36", "Q2")]
    assert (await StructuredVerifier(Data(rows)).verify("City is the capital of Country."))[
        "status"
    ] == "STRUCTURED_INSUFFICIENT"
    assert (
        applicability(statement("P36"), ParsedClaim("Country", "P36", "City", year=1950), date.today())
        == "historical_scope_not_established"
    )


async def test_unknown_qualifiers_and_malformed_statement_never_support():
    for row in [statement(qualifiers={"P1310": []}), {"id": "wrong"}]:
        result = await StructuredVerifier(Data([row])).verify("Work was written by Author.")
        assert result["status"] in {"STRUCTURED_INSUFFICIENT", "STRUCTURED_ERROR"}


async def test_lookup_exact_aliases_disambiguation_cache_and_fixed_host():
    calls = []

    async def handler(request):
        calls.append(request)
        assert str(request.url).startswith("https://www.wikidata.org/w/api.php?")
        assert request.headers["User-Agent"] == "AegisTest/1.0"
        p = request.url.params
        if p["action"] == "wbsearchentities":
            return httpx.Response(200, json={"search": [{"id": "Q1"}, {"id": "Q3"}]})
        if p["action"] == "wbgetentities":
            return httpx.Response(
                200, json={"entities": {q: {"labels": {"en": {"value": "Work"}}} for q in ("Q1", "Q3")}}
            )
        return httpx.Response(200, json={"claims": {"P50": [statement()] if p["entity"] == "Q1" else []}})

    settings = Settings(_env_file=None, wikimedia_user_agent="AegisTest/1.0")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = WikidataProvider(Transport(client, settings))
        resolved, candidates = await provider.resolve("Work", "P50")
        assert resolved["qid"] == "Q1" and len(candidates) == 2
        assert (await provider.resolve("Work"))[0] is None
        assert (await provider.resolve("Work", "P50"))[0]["qid"] == "Q1"
        assert len(calls) == 4 and provider.counts["cache_hits"] > 0


async def test_rate_limit_cooldown_and_malformed_responses():
    async def handler(request):
        return httpx.Response(429, headers={"Retry-After": "80"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = WikidataProvider(Transport(client, Settings(_env_file=None)))
        verifier = StructuredVerifier(provider)
        result = await verifier.verify("Work was written by Author.")
        assert result["status"] == "STRUCTURED_ERROR" and result["retry_after_seconds"] == 80
        assert (await verifier.verify("Work was written by Author."))["status"] == "STRUCTURED_ERROR"
        assert provider.counts["requests"] == 1


def test_combined_disagreement_never_overrides_or_has_production_authority():
    left = {"status": "STRUCTURED_SUPPORTED"}
    right = {"claims": [{"experimental_status": "CONTRADICTED"}]}
    assert disagreement(left, right)
    assert combined_status(left, right) == "EXPERIMENTAL_INSUFFICIENT_EVIDENCE"


def test_route_is_opt_in_loopback_and_development_only():
    for enabled, env, address, host in [
        (False, "development", "127.0.0.1", "localhost"),
        (True, "production", "127.0.0.1", "localhost"),
        (True, "development", "203.0.113.1", "localhost"),
        (True, "development", "127.0.0.1", "example.org"),
    ]:
        settings = Settings(_env_file=None, aegis_structured_verification_enabled=enabled, backend_env=env)
        with TestClient(create_app(settings), base_url=f"http://{host}", client=(address, 50000)) as client:
            assert (
                client.post(
                    "/api/experimental/inspect-structured", json={"claims": ["Work was written by Author."]}
                ).status_code
                == 404
            )


async def test_claim_reuse_never_calls_generation_or_hosted_models():
    pipeline = SimpleNamespace(settings=Settings(_env_file=None), models=None)
    runner = StructuredInspection(StructuredVerifier(Data([statement()])), pipeline)
    result = await runner.inspect(StructuredInspectionRequest(claims=["Work was written by Author."]), "id")
    assert result["claims"][0]["structured"]["status"] == "STRUCTURED_SUPPORTED"
    assert result["production_decision_authority"] is False


async def test_comparison_conflict_stays_review_without_changing_production():
    class NLI:
        async def inspect_predefined_claim(self, claim, request_id):
            return {"claims": [{"experimental_status": "CONTRADICTED"}]}

    pipeline = SimpleNamespace(settings=Settings(_env_file=None), models=None)
    runner = StructuredInspection(StructuredVerifier(Data([statement()])), pipeline, NLI())
    result = await runner.inspect(
        StructuredInspectionRequest(claims=["Work was written by Author."], compare_nli=True), "id"
    )
    assert result["claims"][0]["disagreement"] is True
    assert result["claims"][0]["combined_status"] == "EXPERIMENTAL_INSUFFICIENT_EVIDENCE"
    assert result["production_decision_authority"] is False


async def test_multiple_current_capitals_and_historical_inapplicability():
    rows = [statement("P36"), statement("P36", "Q3")]
    assert (await StructuredVerifier(Data(rows)).verify("City is a capital of Country."))[
        "status"
    ] == "STRUCTURED_SUPPORTED"
    rows[0]["qualifiers"] = {"P582": [time_snak(1960)]}
    assert (await StructuredVerifier(Data(rows)).verify("City is the capital of Country."))[
        "status"
    ] == "STRUCTURED_INSUFFICIENT"
