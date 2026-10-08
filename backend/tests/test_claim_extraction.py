import json

import httpx
import pytest

from app.claim_extraction import extraction_mode, ground_claims, normalize_provenance, validate_provenance
from app.config import Settings
from app.providers import (
    CLAIM_INSTRUCTION,
    CONTEXTUAL_CLAIM_INSTRUCTION,
    STANDARD_CLAIM_INSTRUCTION,
    RemoteModels,
    Transport,
    parse_claim_extraction,
)
from app.schemas import AtomicClaim, ClaimExtraction


def claim(text, quote, index=0, verifiable=True, claim_type="factual", contextualized=False):
    return AtomicClaim(
        text=text,
        verifiable=verifiable,
        claim_type=claim_type,
        source_sentence_index=index,
        source_quote=quote,
        contextualized=contextualized,
    )


@pytest.mark.parametrize(
    "source,claims",
    [
        (
            "Marie Curie was born in Warsaw and won two Nobel Prizes.",
            [
                claim("Marie Curie was born in Warsaw.", "Marie Curie was born in Warsaw"),
                claim("Marie Curie won two Nobel Prizes.", "won two Nobel Prizes"),
            ],
        ),
        (
            "The Eiffel Tower opened in 1889.",
            [claim("The Eiffel Tower opened in 1889.", "opened in 1889")],
        ),
        (
            "Alexander Fleming discovered penicillin in 1928.",
            [claim("Alexander Fleming discovered penicillin in 1928.", "discovered penicillin in 1928")],
        ),
        (
            "The experiment increased accuracy but reduced recall.",
            [
                claim("The experiment increased accuracy.", "increased accuracy"),
                claim("The experiment reduced recall.", "reduced recall"),
            ],
        ),
        ("Nobody has walked on Mars.", [claim("Nobody has walked on Mars.", "Nobody has walked")]),
        (
            "The drug may reduce symptoms.",
            [claim("The drug may reduce symptoms.", "may reduce symptoms")],
        ),
        (
            "The tower did not open in 1888; it opened in 1889.",
            [
                claim("The tower did not open in 1888.", "did not open in 1888"),
                claim("The tower opened in 1889.", "opened in 1889"),
            ],
        ),
    ],
)
def test_atomic_regression_cases_are_grounded(source, claims):
    extraction = ClaimExtraction(claims=claims)
    validate_provenance(source, extraction)
    assert ground_claims(source, extraction).claims == claims


@pytest.mark.parametrize(
    "source,claims",
    [
        (
            "Paris is beautiful.",
            [claim("Paris is beautiful.", "Paris is beautiful", verifiable=False, claim_type="opinion")],
        ),
        (
            "I think Paris is beautiful.",
            [claim("Paris is beautiful.", "Paris is beautiful", verifiable=False, claim_type="opinion")],
        ),
        ("Please explain photosynthesis.", []),
        (
            "Humans may land on Mars in the 2030s.",
            [
                claim(
                    "Humans may land on Mars in the 2030s.",
                    "may land on Mars in the 2030s",
                    verifiable=False,
                    claim_type="conversational",
                )
            ],
        ),
        ("", []),
    ],
)
def test_nonfactual_policy_and_empty_answer(source, claims):
    extraction = ClaimExtraction(claims=claims)
    validate_provenance(source, extraction)
    assert not [item for item in extraction.claims if item.verifiable and item.claim_type == "factual"]


def test_provenance_number_duplicate_and_unsupported_extra_guards():
    source = "The Eiffel Tower opened in 1889."
    extraction = ClaimExtraction(
        claims=[
            claim(source, "opened in 1889"),
            claim("In 1889, the Eiffel Tower opened.", "opened in 1889"),
            claim("Gustave Eiffel designed the tower.", "Eiffel Tower"),
            claim("The Eiffel Tower opened in 1989.", "opened in 1889"),
        ]
    )
    result = ground_claims(source, extraction)
    assert [item.text for item in result.claims] == [source]
    assert result.discarded_count == 3
    assert set(result.warnings) == {"duplicate_claim", "unsupported_claim"}


def test_source_quote_validation_rejects_missing_support():
    item = claim("The tower opened in 1889.", "missing quote")
    with pytest.raises(ValueError):
        validate_provenance("The tower opened in 1889.", ClaimExtraction(claims=[item]))


def test_existing_but_misaligned_source_index_is_repaired_locally():
    source = "Tower\nThe tower opened in 1889."
    item = claim("The tower opened in 1889.", "opened in 1889", index=0)
    extraction = ClaimExtraction(claims=[item])
    result = normalize_provenance(source, extraction)
    assert result.invalid_count == 0
    assert result.repaired_count == 1
    assert result.claims[0].source_sentence_index == 1


def test_repeated_quote_uses_model_mapping_without_inventing_provenance():
    source = "It opened on Monday. It opened on Tuesday."
    item = claim("It opened on Tuesday.", "It opened", index=1)
    extraction = ClaimExtraction(claims=[item])
    validate_provenance(source, extraction)
    result = ground_claims(source, extraction)
    assert result.claims == [item]
    assert "invalid_source_mapping" not in result.warnings


def test_accent_normalization_does_not_trigger_entity_discard():
    source = "José Álvarez won the prize."
    item = claim("Jose Alvarez won the prize.", "won the prize")
    result = ground_claims(source, ClaimExtraction(claims=[item]))
    assert result.claims == [item]
    assert not result.warnings


def test_parser_bounds_malformed_and_prompt_policy():
    raw_claims = [
        {
            "text": f"Fact {index}",
            "verifiable": True,
            "claim_type": "factual",
            "source_sentence_index": 0,
            "source_quote": "Fact",
            "contextualized": False,
        }
        for index in range(20)
    ]
    result, limited = parse_claim_extraction(json.dumps({"claims": raw_claims}), 10)
    assert len(result.claims) == 10 and limited
    with pytest.raises(ValueError):
        parse_claim_extraction("not json", 10)
    for required in ("background knowledge", "Preserve negation, hedging, quantities, and dates"):
        assert required in CLAIM_INSTRUCTION
    for required in ("source_sentence_index", "source_quote"):
        assert required in CONTEXTUAL_CLAIM_INSTRUCTION


@pytest.mark.parametrize(
    "prompt,answer,expected",
    [
        ("Tell me about Curie", "Marie Curie was born in Warsaw and won two Nobel Prizes.", "standard"),
        ("Who discovered penicillin?", "Alexander Fleming discovered penicillin in 1928.", "standard"),
        ("When did it open?", "The Eiffel Tower opened in 1889.", "standard"),
        ("When did the Eiffel Tower open?", "1889", "contextual"),
        ("Who discovered penicillin?", "Alexander Fleming.", "contextual"),
        ("What is the capital of France?", "Paris.", "contextual"),
        ("Did the experiment succeed?", "No.", "contextual"),
    ],
)
def test_extraction_mode_router(prompt, answer, expected):
    assert extraction_mode(prompt, answer) == expected


async def test_standard_path_uses_high_coverage_prompt():
    answer = "Marie Curie was born in Warsaw and won two Nobel Prizes."
    content = {
        "claims": [
            {
                "text": "Marie Curie was born in Warsaw.",
                "verifiable": True,
                "claim_type": "factual",
            },
            {
                "text": "Marie Curie won two Nobel Prizes.",
                "verifiable": True,
                "claim_type": "factual",
            },
        ]
    }

    async def handler(request):
        payload = json.loads(request.content)
        assert payload["messages"][0]["content"] == STANDARD_CLAIM_INSTRUCTION
        assert "USER PROMPT" not in payload["messages"][1]["content"]
        return httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}]},
        )

    settings = Settings(_env_file=None, groq_api_key="test-only")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result, diagnostics = await RemoteModels(Transport(client, settings), settings).extract_claims(
            "Tell me about Marie Curie", answer
        )
    assert len(result.claims) == 2
    assert result.claims[0].source_quote is None
    assert diagnostics.extraction_mode == "standard"


@pytest.mark.parametrize(
    "prompt,answer,text,quote",
    [
        (
            "In what year did the Eiffel Tower open?",
            "1889",
            "The Eiffel Tower opened in 1889.",
            "1889",
        ),
        (
            "Who discovered penicillin?",
            "Alexander Fleming.",
            "Alexander Fleming discovered penicillin.",
            "Alexander Fleming",
        ),
        (
            "What is the capital of France?",
            "Paris.",
            "Paris is the capital of France.",
            "Paris",
        ),
        (
            "Did the experiment succeed?",
            "No.",
            "The experiment did not succeed.",
            "No",
        ),
    ],
)
async def test_contextualized_short_answers(prompt, answer, text, quote):
    content = {
        "claims": [
            {
                "text": text,
                "verifiable": True,
                "claim_type": "factual",
                "source_sentence_index": 0,
                "source_quote": quote,
                "contextualized": True,
            }
        ]
    }

    async def handler(request):
        payload = json.loads(request.content)
        assert payload["messages"][0]["content"] == CONTEXTUAL_CLAIM_INSTRUCTION
        return httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}]},
        )

    settings = Settings(_env_file=None, groq_api_key="test-only")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result, diagnostics = await RemoteModels(Transport(client, settings), settings).extract_claims(
            prompt, answer
        )
    assert [item.text for item in result.claims] == [text]
    assert result.claims[0].contextualized
    assert diagnostics.extraction_mode == "contextual"
    assert diagnostics.first_pass_success


@pytest.mark.parametrize(
    "prompt,answer",
    [
        ("Did Fleming discover penicillin or insulin?", "Yes."),
        ("What happened?", "1889"),
    ],
)
async def test_ambiguous_contextualization_returns_uncertainty_without_request(prompt, answer):
    async def handler(request):
        raise AssertionError("ambiguous contextualization must not call Groq")

    settings = Settings(_env_file=None, groq_api_key="test-only")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result, diagnostics = await RemoteModels(Transport(client, settings), settings).extract_claims(
            prompt, answer
        )
    assert result.claims == []
    assert diagnostics.extraction_mode == "contextual"
    assert diagnostics.extraction_failed and diagnostics.grounding_warning
    assert diagnostics.failure_categories == ("AMBIGUOUS_CONTEXTUALIZATION",)


@pytest.mark.parametrize(
    "prompt,answer,text",
    [
        (
            "Which scientist, Fleming or Curie, discovered it?",
            "Yes.",
            "Fleming discovered it.",
        ),
        ("What happened?", "1889.", "The event happened in 1889."),
        (
            "When did the Eiffel Tower open?",
            "1889.",
            "The Eiffel Tower opened in Paris in 1889.",
        ),
    ],
)
def test_ambiguous_or_expanded_contextualization_is_discarded(prompt, answer, text):
    item = claim(text, answer.strip("."), contextualized=True)
    result = ground_claims(answer, ClaimExtraction(claims=[item]), prompt)
    assert result.claims == []
    assert result.discarded_count == 1


def test_provenance_normalizes_punctuation_whitespace_and_index_only():
    extraction = ClaimExtraction(claims=[claim("The value was 1889.", "  1889. ", index=1)])
    result = normalize_provenance("Value:\n1889", extraction)
    assert result.invalid_count == 0
    assert result.repaired_count == 1
    assert result.claims[0].source_sentence_index == 1
    assert result.claims[0].source_quote == "1889"
    assert result.claims[0].text == "The value was 1889."


def test_contextualized_hedge_cannot_be_removed():
    item = claim(
        "The Eiffel Tower opened in 1889.",
        "Probably 1889",
        contextualized=True,
    )
    result = ground_claims(
        "Probably 1889.", ClaimExtraction(claims=[item]), "When did the Eiffel Tower open?"
    )
    assert result.claims == []
    assert result.discard_reasons == ("hedge_mismatch",)


def test_unnecessary_contextualization_is_normalized_to_answer_grounded():
    item = claim(
        "Alexander Fleming discovered penicillin in 1928.",
        "Alexander Fleming discovered penicillin in 1928.",
        contextualized=True,
    )
    result = ground_claims(
        "Alexander Fleming discovered penicillin in 1928.",
        ClaimExtraction(claims=[item]),
        "Who discovered penicillin?",
    )
    assert len(result.claims) == 1
    assert result.claims[0].contextualized is False


async def test_one_retry_after_invalid_provenance():
    calls = []

    async def handler(request):
        calls.append(json.loads(request.content))
        quote = "not in answer" if len(calls) == 1 else "1889"
        content = {
            "claims": [
                {
                    "text": "The Eiffel Tower opened in 1889.",
                    "verifiable": True,
                    "claim_type": "factual",
                    "source_sentence_index": 0,
                    "source_quote": quote,
                    "contextualized": True,
                }
            ]
        }
        return httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}]},
        )

    settings = Settings(_env_file=None, groq_api_key="test-only")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result, diagnostics = await RemoteModels(Transport(client, settings), settings).extract_claims(
            "When did the Eiffel Tower open?", "1889"
        )
    assert len(calls) == 2
    assert len(result.claims) == 1
    assert diagnostics.retry_count == 1
    assert diagnostics.structured_output_failures == 0
    assert diagnostics.provenance_failures == 1
    assert "previous result" in calls[1]["messages"][1]["content"]


async def test_two_malformed_outputs_degrade_to_empty_extraction():
    async def handler(request):
        return httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": "not json"}}]},
        )

    settings = Settings(_env_file=None, groq_api_key="test-only")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result, diagnostics = await RemoteModels(Transport(client, settings), settings).extract_claims(
            "An answer."
        )
    assert result.claims == []
    assert diagnostics.retry_count == 1
    assert diagnostics.extraction_failed and diagnostics.grounding_warning


def test_quote_spanning_sentence_boundary_is_invalid_provenance():
    item = claim("Another fact was asserted.", "fact. Another", index=1)
    result = normalize_provenance("One fact. Another fact was asserted.", ClaimExtraction(claims=[item]))
    assert result.claims == []
    assert result.invalid_count == 1
