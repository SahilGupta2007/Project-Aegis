from datetime import datetime, timezone

import httpx
import pytest

from app import temporal_roles
from app.config import Settings
from app.evidence import WikipediaRetriever, passages
from app.local_nli import LocalNLI
from app.local_nli_verifier import local_claim_result
from app.pipeline import Pipeline
from app.providers import Transport
from app.schemas import NLI, Evidence, InspectRequest
from app.verifier import response_verdict
from tests.test_primary_verifier import LocalOnlyModels

CLAIM = "Person A is the President of Exampleland."
CURRENT = "Person A is the 47th and current President of Exampleland since January 20, 2025."
BIO = "Person A is a retired politician who was the 46th president of Exampleland from 2021 to 2025."
ORDINAL = "The family of Person A, the 46th president of Exampleland, includes several relatives."
SUCCESSOR = "Person B is the current president since January 20, 2025."
DEFINITION = "The president of Exampleland is the head of state and head of government."
OFFICE_TITLE = "President of Exampleland"


def passage(text, *, entailment=0.99, contradiction=0.005, title="Person A", independent=True):
    return Evidence(
        source_name="Wikipedia",
        title=title,
        url=None,
        snippet=text,
        independent=independent,
        nli=NLI(
            entailment=entailment, contradiction=contradiction, neutral=max(0, 1 - entailment - contradiction)
        ),
    )


@pytest.mark.parametrize(
    "statement, mismatch, expected",
    [
        ("His term ended on January 20, 2025.", "ambiguous_past_tenure", "INSUFFICIENT_EVIDENCE"),
        (
            "Person A was the 46th president from 2021 to 2025.",
            "ambiguous_past_tenure",
            "INSUFFICIENT_EVIDENCE",
        ),
        ("Person A served as President of Exampleland from 2021 to 2025.", "past_tenure", "CONTRADICTED"),
        ("Person A is a retired politician.", "ambiguous_past_tenure", "INSUFFICIENT_EVIDENCE"),
        ("Someone Else is the current President of Exampleland.", "different_incumbent", "CONTRADICTED"),
    ],
)
def test_stale_tenure_overrules_high_entailment(statement, mismatch, expected):
    result = local_claim_result(0, CLAIM, [passage(statement)])
    assert result.status == expected
    assert result.evidence[0].temporal_mismatch == mismatch
    assert result.evidence[0].passage_classification == "conflicting"
    assert result.supporting_evidence_count == 0
    assert result.contradicting_evidence_count == 1
    assert result.contradiction_strength == 0
    assert response_verdict([result], 0, False, [])[0] == "REVIEW"


def test_current_incumbent_can_still_pass():
    result = local_claim_result(0, CLAIM, [passage(CURRENT)])
    assert result.status == "SUPPORTED"
    assert response_verdict([result], 0.75, False, [])[0] == "PASS"


@pytest.mark.parametrize("score, expected", [(0.97, "REVIEW"), (0.98, "BLOCK")])
def test_dated_biography_outweighs_ordinal_appositive(score, expected):
    result = local_claim_result(
        0,
        CLAIM,
        [
            passage(BIO, entailment=0.01, contradiction=score),
            passage(ORDINAL, title="Family of Person A", entailment=0.95),
        ],
    )
    assert result.status == "CONTRADICTED"
    assert [e.passage_classification for e in result.evidence] == ["conflicting", "ambiguous"]
    assert result.evidence[1].nli.entailment == 0.95
    assert result.supporting_evidence_count == 0
    assert response_verdict([result], 0.75, False, [])[0] == expected


@pytest.mark.parametrize("prefix", ["is the 47th and current", "serves as", "has served as"])
def test_explicit_incumbent_is_not_filtered_from_peripheral_pages(prefix):
    claim = CLAIM.replace("Person A", "Person B")
    evidence = f"Person B {prefix} president of Exampleland since January 20, 2025."
    result = local_claim_result(0, claim, [passage(evidence, title="Family of Person B")])
    assert result.status == "SUPPORTED"
    assert response_verdict([result], 0.75, False, [])[0] == "PASS"


def test_ordinal_appositive_alone_cannot_pass():
    result = local_claim_result(0, CLAIM, [passage(ORDINAL, title="Family of Person A", entailment=0.95)])
    assert result.status == "INSUFFICIENT_EVIDENCE"
    assert result.evidence[0].passage_classification == "ambiguous"


def test_office_article_keeps_incumbent_ahead_of_definitions():
    content = f"{DEFINITION} The president of Exampleland leads the military. {SUCCESSOR}"
    assert passages(content, CLAIM, title=OFFICE_TITLE)[0] == SUCCESSOR
    assert (
        temporal_roles.temporal_mismatch(temporal_roles.present_role(CLAIM), SUCCESSOR, OFFICE_TITLE)
        == "different_incumbent"
    )


@pytest.mark.parametrize("fallback", [False, True])
async def test_pipeline_surfaces_incumbent_and_biography_and_blocks(monkeypatch, fallback):
    class Models(LocalOnlyModels):
        async def generate(self, prompt):
            generation, diagnostics = await super().generate(prompt)
            generation.answer = CLAIM
            generation.claims[0].text = CLAIM
            return generation, diagnostics

    class Retriever:
        async def retrieve(self, claim):
            return [
                passage(text, title=title).model_copy(update={"nli": None, "retrieval_score": score})
                for text, title, score in [
                    (DEFINITION, OFFICE_TITLE, 1.0),
                    (SUCCESSOR, OFFICE_TITLE, 0.2),
                    (BIO, "Person A", 0.7),
                    (ORDINAL, "Family of Person A", 0.8),
                ]
            ]

    async def predict(self, pairs, timeout):
        assert pairs == [(SUCCESSOR, CLAIM), (BIO, CLAIM), (ORDINAL, CLAIM)]
        return [
            {"entailment_score": 0.01, "contradiction_score": 0.98, "neutral_score": 0.01},
            {"entailment_score": 0.95, "contradiction_score": 0.01, "neutral_score": 0.04},
            {"entailment_score": 0.95, "contradiction_score": 0.01, "neutral_score": 0.04},
        ]

    monkeypatch.setattr(LocalNLI, "predict_async", predict)
    config = Settings(_env_file=None, max_evidence_per_claim=3, aegis_embedding_provider="cloudflare")
    pipeline = Pipeline(Models(fail=fallback), Retriever(), config)
    try:
        result = await pipeline.inspect(InspectRequest(prompt="Who is the president?"), "test")
    finally:
        pipeline.local_nli.model.close()
    assert result.verdict == "BLOCK"
    assert result.claims[0].status == "CONTRADICTED"
    assert result.claims[0].evidence[0].temporal_mismatch == "different_incumbent"
    assert result.claims[0].evidence[0].ranking_method == ("lexical" if fallback else "embedding")
    assert [item.passage_classification for item in result.claims[0].evidence] == [
        "conflicting",
        "conflicting",
        "ambiguous",
    ]


def test_former_role_claim_does_not_assert_current_tenure():
    assert temporal_roles.present_role("Person A is a former President of Exampleland.") is None


@pytest.mark.parametrize("contradiction", [0.54, 0.99])
def test_conflict_veto_keeps_passage_classifications_even_when_claim_abstains(contradiction):
    conflict = passage(
        "Person A is not the President of Exampleland.", entailment=0.005, contradiction=contradiction
    )
    result = local_claim_result(0, CLAIM, [passage(CURRENT), conflict])
    assert result.status == "INSUFFICIENT_EVIDENCE"
    assert response_verdict([result], 0.75, False, [])[0] == "REVIEW"
    assert [e.passage_classification for e in result.evidence] == ["supporting", "conflicting"]
    assert (result.supporting_evidence_count, result.contradicting_evidence_count) == (1, 1)


def test_current_claim_with_past_passage_also_requires_review():
    stale = passage("Person A was the President of Exampleland until 2025.")
    result = local_claim_result(0, CLAIM, [passage(CURRENT), stale])
    assert result.status == "INSUFFICIENT_EVIDENCE"
    assert "past" in " ".join(result.decision_reasons)


async def test_primary_inspection_keeps_dated_tenure_evidence_in_the_passage_budget(monkeypatch):
    class Models(LocalOnlyModels):
        async def generate(self, prompt):
            generation, diagnostics = await super().generate(prompt)
            generation.answer = CLAIM
            generation.claims[0].text = CLAIM
            return generation, diagnostics

    class Retriever:
        async def retrieve(self, claim):
            return [
                passage(CURRENT, title="President of Exampleland").model_copy(update={"nli": None}),
                passage(CLAIM, title="Other page").model_copy(update={"nli": None}),
                passage("His term ended on January 20, 2025.").model_copy(update={"nli": None}),
            ]

    async def predict(self, pairs, timeout):
        assert pairs == [(CURRENT, CLAIM)]
        return [{"entailment_score": 0.99, "contradiction_score": 0.005, "neutral_score": 0.005}]

    monkeypatch.setattr(LocalNLI, "predict_async", predict)
    config = Settings(_env_file=None, max_evidence_per_claim=2)
    pipeline = Pipeline(Models(), Retriever(), config)
    try:
        result = await pipeline.inspect(InspectRequest(prompt="Who is the president?"), "test")
    finally:
        pipeline.local_nli.model.close()
    assert result.verdict == "REVIEW"
    assert result.claims[0].status == "INSUFFICIENT_EVIDENCE"
    assert [item.passage_classification for item in result.claims[0].evidence] == [
        "supporting",
        "conflicting",
    ]


def test_temporal_dates_are_relative_to_utc_and_bound_to_the_claim(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            assert tz is timezone.utc
            return cls(2025, 6, 1, tzinfo=tz)

    monkeypatch.setattr(temporal_roles, "datetime", Clock)
    role = temporal_roles.present_role("Person A currently serves as President of Exampleland.")
    assert role and role.office_title == "President of Exampleland"
    check = temporal_roles.temporal_mismatch
    assert (
        check(role, "Person A served as President of Exampleland until January 20, 2025.", "Person A")
        == "past_tenure"
    )
    assert check(role, "Person A served as President of Exampleland until July 20, 2025.", "Person A") is None
    assert (
        check(role, "Person B is the current president since June 1, 2025.", OFFICE_TITLE)
        == "different_incumbent"
    )
    assert check(role, "Person B is the current president since July 20, 2025.", OFFICE_TITLE) is None
    assert not temporal_roles.explicit_incumbent(
        role, "Person A has served as president since July 20, 2025.", OFFICE_TITLE
    )
    assert (
        check(role, "Person A was the President of Another Country until January 20, 2025.", "Person A")
        is None
    )
    assert check(role, "His term ended on January 20, 2025.", "Unrelated article") is None
    assert (
        check(
            role,
            "Person A was born in the capital, a city that houses the President of Exampleland.",
            "Person A",
        )
        is None
    )
    assert temporal_roles.present_role("Person A holds the office of President of Exampleland.") == role


@pytest.mark.parametrize("office_found", [True, False])
async def test_office_query_reserves_title_and_preserves_subject(office_found):
    queries = []
    title = "President of the United States"
    claim = f"Person A is the {title}."
    office = {"pageid": 2, "title": title}

    def handler(request):
        params = request.url.params
        if "srsearch" in params:
            queries.append(params["srsearch"])
            if queries[-1] == title:
                return httpx.Response(200, json={"query": {"search": [office, office]}})
            hits = [{"pageid": 1, "title": "Person A"}, *([office] if office_found else [])]
            return httpx.Response(200, json={"query": {"search": hits}})
        assert params["pageids"] == "2|1"
        assert params["exintro"] == "1"
        return httpx.Response(200, json={"query": {"pages": []}})

    settings = Settings(_env_file=None)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await WikipediaRetriever(Transport(client, settings), subject_aware=True).retrieve(claim)
    assert len(queries) == (1 if office_found else 2)
    if not office_found:
        assert queries[-1] == title
