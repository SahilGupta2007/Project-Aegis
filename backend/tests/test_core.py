import json

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.deterministic import check
from app.providers import normalize_nli, parse_generation
from app.schemas import NLI, Evidence, InspectRequest
from app.text import coverage
from app.verifier import response_verdict, verify_claim


@pytest.mark.parametrize(
    "payload",
    [
        {"prompt": ""},
        {"prompt": " "},
        {"prompt": "a" * 6001},
        {"prompt": "x", "threshold": -0.1},
        {"prompt": "x", "threshold": 1.1},
        {"prompt": "x", "threshold": True},
        {"prompt": "x", "threshold": "0.75"},
        {"prompt": "x", "threshold": float("nan")},
        {"prompt": "x", "context": "a" * 12001},
        {"prompt": "x", "url": "http://localhost"},
    ],
)
def test_request_validation(payload):
    with pytest.raises(ValidationError):
        InspectRequest.model_validate(payload)


def test_threshold_endpoints():
    assert InspectRequest(prompt=" x ", threshold=0).prompt == "x"
    assert InspectRequest(prompt="x", threshold=1).threshold == 1


@pytest.mark.parametrize(
    "origin",
    ["*", "null", "javascript:alert(1)", "https://example.com/path", "https://user@example.com"],
)
def test_cors_requires_exact_http_origins(origin):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, allowed_origins=origin)


def test_parsing_limits_and_fences():
    raw = {
        "answer": "Some facts.",
        "claims": [
            {
                "text": f"Fact {i}",
                "verifiable": True,
                "claim_type": "factual",
                "source_sentence_index": 0,
                "source_quote": "Some facts",
                "contextualized": False,
            }
            for i in range(20)
        ],
    }
    result, truncated = parse_generation("```json\n" + json.dumps(raw) + "\n```", 8)
    assert len(result.claims) == 8 and truncated


@pytest.mark.parametrize("raw", ['{"answer":"x"}', "[]", "not json", '{"answer":"x","claims":[{}]}'])
def test_bad_parsing(raw):
    with pytest.raises((ValueError, ValidationError)):
        parse_generation(raw, 8)


@pytest.mark.parametrize(
    "claim,evidence,flag",
    [
        ("The Eiffel Tower opened in 1989.", "The Eiffel Tower opened in 1889.", "year_mismatch"),
        ("The bridge contains 10 arches.", "The bridge contains 100 arches.", "integer_mismatch"),
        ("The bridge measures 12.5 meters.", "The bridge measures 10.5 meters.", "decimal_mismatch"),
        ("The fee is 20% of the total.", "The fee is 10% of the total.", "percentage_mismatch"),
        ("The ticket price is $20.", "The ticket price is $30.", "currency_mismatch"),
        ("The tower is not open to visitors.", "The tower is open to visitors.", "negation_mismatch"),
        ("The launch date is January 2, 2020.", "The launch date is January 3, 2020.", "date_mismatch"),
        ("The bridge length is 5 km.", "The bridge length is 5 miles.", "unit_mismatch"),
        (
            "The medal was awarded to Marie Curie.",
            "The medal was awarded to Pierre Curie.",
            "entity_mismatch",
        ),
    ],
)
def test_mismatch_categories(claim, evidence, flag):
    assert getattr(check(claim, evidence), flag)


def test_absent_values_and_unrelated_text_not_conflicts():
    assert check("The population is 1000.", "The population is 2000.").numeric_mismatch
    assert not check("The tower opened in 1889.", "The tower is open to visitors.").numeric_mismatch
    assert not check("The tower opened in 1889.", "A satellite crashed in 2020.").numeric_mismatch
    assert not check("The population is 1,000.", "The population is 1000.").numeric_mismatch
    assert not check(
        "The tower opened in 1889.", "The tower opened in 1889. It was refurbished in 1989."
    ).year_mismatch


def test_equivalent_quantity_spellings_are_not_conflicts():
    assert not check("The route is 5 km long.", "The route is 5 kilometers long.").unit_mismatch
    assert not check(
        "The fee is 10% of the total.", "The fee is 10 percent of the total."
    ).percentage_mismatch
    assert not check("The price is $1,000.", "The price is $1000.").currency_mismatch


def test_nli_explicit_mapping():
    raw = [
        {"label": "NEUTRAL", "score": 0.03},
        {"label": "CONTRADICTION", "score": 0.95},
        {"label": "ENTAILMENT", "score": 0.02},
    ]
    assert normalize_nli([raw]).contradiction == 0.95
    raw[0]["label"] = "LABEL_1"
    with pytest.raises(ValueError):
        normalize_nli(raw)
    assert normalize_nli(raw, {"label_1": "neutral"}).neutral == 0.03


@pytest.mark.parametrize("score", [float("nan"), -1, 2, "0.95", True])
def test_nli_rejects_bad_scores(score):
    with pytest.raises(ValueError):
        normalize_nli(
            [
                {"label": "entailment", "score": score},
                {"label": "contradiction", "score": 0.02},
                {"label": "neutral", "score": 0.03},
            ]
        )


def test_nli_incomplete_or_unnormalized():
    with pytest.raises(ValueError):
        normalize_nli([{"label": "entailment", "score": 1}])
    with pytest.raises(ValueError):
        normalize_nli(
            [{"label": label, "score": 0.5} for label in ["entailment", "neutral", "contradiction"]]
        )


def source(kind="support", independent=True):
    return Evidence(
        source_name="Wikipedia",
        title="Tower",
        url="https://en.wikipedia.org/wiki/Tower",
        snippet="The Eiffel Tower opened in 1889.",
        independent=independent,
        retrieval_score=0.9,
        nli=NLI(
            entailment=0.95 if kind == "support" else 0.02,
            contradiction=0.95 if kind == "contra" else 0.02,
            neutral=0.03,
        ),
    )


def test_claim_and_response_rules():
    supported = verify_claim(0, "Tower", [source()])
    contradicted = verify_claim(1, "Tower", [source("contra")])
    unknown = verify_claim(2, "Tower", [])
    assert supported.status == "SUPPORTED"
    assert contradicted.status == "CONTRADICTED"
    assert unknown.status == "INSUFFICIENT_EVIDENCE"
    assert response_verdict([supported], 0.75, False, [])[0] == "PASS"
    assert response_verdict([supported, contradicted], 0.75, False, [])[0] == "BLOCK"
    assert response_verdict([contradicted], 0.75, True, [])[0] == "REVIEW"
    assert response_verdict([unknown], 0, False, [])[0] == "REVIEW"
    assert response_verdict([contradicted], 0.99, False, [])[0] == "REVIEW"
    assert response_verdict([supported], 0.75, True, [])[0] == "REVIEW"
    assert response_verdict([supported], 0.75, False, ["failure"])[0] == "REVIEW"
    assert response_verdict([], 0.75, False, [])[0] == "PASS"


def test_ambiguous_or_nonindependent_evidence():
    assert verify_claim(0, "Tower", [source(), source("contra")]).status == "INSUFFICIENT_EVIDENCE"
    assert verify_claim(0, "Tower", [source(independent=False)]).status == "INSUFFICIENT_EVIDENCE"
    irrelevant = source()
    irrelevant.retrieval_score = 0.1
    assert verify_claim(0, "Tower", [irrelevant]).status == "INSUFFICIENT_EVIDENCE"
    mismatch = source()
    mismatch.mismatches.year_mismatch = True
    assert verify_claim(0, "Tower", [mismatch]).status == "INSUFFICIENT_EVIDENCE"
    assert verify_claim(0, "Tower", [source(), source()]).signals.source_support_count == 1


def test_coverage():
    assert coverage("The Eiffel Tower opened in 1989.", ["The Eiffel Tower opened in 1889."])[1]
    assert coverage("The tower is not open to visitors.", ["The tower is open to visitors."])[1]
    assert coverage("The tower opened in 1889.", [])[1]
    assert not coverage("The tower opened in 1889.", ["The tower opened in 1889."])[1]
    assert not coverage("Hello!", [])[1]
