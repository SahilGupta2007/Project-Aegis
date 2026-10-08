from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from app.schemas import AtomicClaim, ClaimExtraction
from app.text import looks_factual, overlap, sentences, tokens

EXTRACTOR_PROMPT_VERSION = "hybrid-standard-contextual-v1"
GROUNDING_GUARD_VERSION = "prompt-answer-fidelity-v2"

NEGATION = re.compile(r"\b(no|not|never|neither|without)\b|n['’]t\b", re.I)
HEDGES = re.compile(r"\b(probably|possibly|perhaps|likely|may|might|approximately|about|around)\b", re.I)
YES_NO = re.compile(r"^(yes|no)[.!]?$", re.I)
PREDICATE = re.compile(
    r"\b(?:am|is|are|was|were|be|been|being|has|have|had|do|does|did|can|could|will|would|"
    r"may|might|must|should|won|born|died|became)\b",
    re.I,
)
QUESTION_START = re.compile(
    r"^(?:who|what|when|where|which|did|does|do|is|are|was|were|has|have|can|could|will|would)\b",
    re.I,
)
CONTENT_STOP = {
    "a",
    "an",
    "the",
    "is",
    "was",
    "were",
    "are",
    "be",
    "been",
    "being",
    "did",
    "does",
    "do",
    "of",
    "in",
    "on",
    "at",
    "to",
    "for",
    "and",
    "or",
    "it",
    "its",
    "has",
    "have",
    "had",
    "by",
    "with",
    "as",
    "from",
    "who",
    "what",
    "when",
    "where",
    "which",
}


@dataclass(frozen=True)
class ProvenanceResult:
    claims: list[AtomicClaim]
    invalid_count: int
    repaired_count: int


@dataclass(frozen=True)
class GroundingResult:
    claims: list[AtomicClaim]
    warnings: tuple[str, ...]
    discarded_count: int
    discard_reasons: tuple[str, ...]


def _fold(text: str) -> str:
    return "".join(
        character
        for character in unicodedata.normalize("NFKD", text.casefold())
        if not unicodedata.combining(character)
    )


def _normalized(text: str) -> str:
    return " ".join(re.findall(r"[a-z]+|\d+(?:\.\d+)?", _fold(text)))


def _token_f1(left: str, right: str) -> float:
    a, b = tokens(left), tokens(right)
    if not a or not b:
        return float(a == b)
    precision, recall = len(a & b) / len(a), len(a & b) / len(b)
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def _entities(text: str) -> set[str]:
    return {
        _fold(match.strip(".-"))
        for match in re.findall(r"\b[A-Z][\w.-]*(?:\s+[A-Z][\w.-]*)*", text)
        if _fold(match.strip(".-")) not in {"a", "an", "the", "in", "on", "it"}
    }


def _lexeme(word: str) -> str:
    word = _fold(word)
    if word == "no":
        return "not"
    if len(word) > 4 and word.endswith("ed"):
        word = word[:-2]
    elif len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 4 and word.endswith("s"):
        word = word[:-1]
    return word


def _content_lexemes(text: str) -> set[str]:
    return {
        lexeme
        for word in re.findall(r"[^\W_]+|\d+(?:[.,]\d+)*", text, re.UNICODE)
        if (lexeme := _lexeme(word)) not in CONTENT_STOP
    }


def _normalized_quote(sentence: str, quote: str) -> str | None:
    if quote in sentence:
        return quote
    source = list(re.finditer(r"[^\W_]+|\d+(?:[.,]\d+)*", sentence, re.UNICODE))
    wanted = [_fold(item.group()) for item in re.finditer(r"[^\W_]+|\d+(?:[.,]\d+)*", quote)]
    if not wanted:
        return None
    source_words = [_fold(item.group()) for item in source]
    for start in range(len(source_words) - len(wanted) + 1):
        if source_words[start : start + len(wanted)] == wanted:
            return sentence[source[start].start() : source[start + len(wanted) - 1].end()]
    return None


def normalize_provenance(answer: str, extraction: ClaimExtraction) -> ProvenanceResult:
    """Repair only deterministic index/quote formatting; never rewrite claim text."""
    source_sentences = sentences(answer)
    valid: list[AtomicClaim] = []
    invalid = repaired = 0
    for claim in extraction.claims:
        if claim.source_quote is None or claim.source_sentence_index is None:
            invalid += 1
            continue
        matches = [
            (index, normalized)
            for index, sentence in enumerate(source_sentences)
            if (normalized := _normalized_quote(sentence, claim.source_quote)) is not None
        ]
        selected = next((item for item in matches if item[0] == claim.source_sentence_index), None)
        if selected is None and len(matches) == 1:
            selected = matches[0]
        if selected is None:
            invalid += 1
            continue
        index, quote = selected
        if index != claim.source_sentence_index or quote != claim.source_quote:
            claim = claim.model_copy(update={"source_sentence_index": index, "source_quote": quote})
            repaired += 1
        valid.append(claim)
    return ProvenanceResult(valid, invalid, repaired)


def validate_provenance(answer: str, extraction: ClaimExtraction) -> None:
    if normalize_provenance(answer, extraction).invalid_count:
        raise ValueError("claim provenance is not an answer substring")


def contextualization_allowed(user_prompt: str, answer: str) -> bool:
    if not user_prompt.strip():
        return False
    if YES_NO.fullmatch(answer.strip()):
        return bool(
            re.match(r"^(did|does|do|is|are|was|were|has|have|can|could|will|would)\b", user_prompt, re.I)
            and not re.search(r"\b(or|either|which)\b", user_prompt, re.I)
            and user_prompt.count("?") <= 1
        )
    if re.match(r"^what (happened|occurred|is it)\??$", user_prompt.strip(), re.I):
        return False
    return len(_content_lexemes(user_prompt)) >= 2


def extraction_mode(user_prompt: str, answer: str) -> Literal["standard", "contextual"]:
    """Route only short, elliptical answers through prompt-aware extraction."""
    if not user_prompt.strip():
        return "standard"
    stripped = answer.strip()
    if "?" not in user_prompt and not QUESTION_START.match(user_prompt.strip()):
        return "standard"
    if YES_NO.fullmatch(stripped):
        return "contextual"
    words = re.findall(r"[^\W_]+|\d+(?:[.,]\d+)*", stripped, re.UNICODE)
    inflected_predicate = any(word[:1].islower() and word.lower().endswith(("ed", "ing")) for word in words)
    if len(words) > 6 or PREDICATE.search(stripped) or inflected_predicate:
        return "standard"
    # ponytail: lexical routing is intentionally narrow; expand only for observed missed ellipses.
    return "contextual"


def factual_content_expected(user_prompt: str, answer: str) -> bool:
    if YES_NO.fullmatch(answer.strip()):
        return contextualization_allowed(user_prompt, answer)
    if any(looks_factual(sentence) for sentence in sentences(answer)):
        return True
    return bool(
        len(answer.split()) <= 5
        and re.match(r"^(who|what|where|which)\b", user_prompt.strip(), re.I)
        and contextualization_allowed(user_prompt, answer)
    )


def ground_claims(answer: str, extraction: ClaimExtraction, user_prompt: str = "") -> GroundingResult:
    """Reject unsupported decomposer output; this deliberately does not judge truth."""
    source_sentences = sentences(answer)
    answer_numbers = set(re.findall(r"\b\d+(?:[.,]\d+)*\b", answer))
    combined = f"{user_prompt}\n{answer}" if user_prompt else answer
    combined_numbers = set(re.findall(r"\b\d+(?:[.,]\d+)*\b", combined))
    combined_folded = _fold(combined)
    combined_lexemes = _content_lexemes(combined)
    answer_folded = _fold(answer)
    answer_lexemes = _content_lexemes(answer)
    kept: list[AtomicClaim] = []
    warnings: list[str] = []
    discard_reasons: list[str] = []
    for claim in extraction.claims:
        text = claim.text
        if (
            claim.contextualized
            and _content_lexemes(text) <= answer_lexemes
            and _entities(text) <= _entities(answer)
            and set(re.findall(r"\b\d+(?:[.,]\d+)*\b", text)) <= answer_numbers
        ):
            claim = claim.model_copy(update={"contextualized": False})
        mapped_sentence = source_sentences[claim.source_sentence_index]
        duplicate = any(
            _normalized(text) == _normalized(previous.text) or _token_f1(text, previous.text) >= 0.95
            for previous in kept
        )
        source_numbers = combined_numbers if claim.contextualized else answer_numbers
        source_folded = combined_folded if claim.contextualized else answer_folded
        extra_numbers = set(re.findall(r"\b\d+(?:[.,]\d+)*\b", text)) - source_numbers
        extra_entities = {entity for entity in _entities(text) if entity not in source_folded}
        reason = None
        if duplicate:
            reason = "duplicate_claim"
        elif claim.contextualized and not contextualization_allowed(user_prompt, answer):
            reason = "ambiguous_contextualization"
        elif claim.contextualized and not _content_lexemes(text) <= combined_lexemes:
            reason = "unsupported_contextual_expansion"
        elif extra_numbers or extra_entities:
            reason = "unsupported_claim"
        elif bool(
            NEGATION.search(answer if YES_NO.fullmatch(answer.strip()) else claim.source_quote)
        ) != bool(NEGATION.search(text)):
            reason = "negation_mismatch"
        elif HEDGES.search(claim.source_quote) and not HEDGES.search(text):
            reason = "hedge_mismatch"
        elif not claim.contextualized and (
            overlap(text, mapped_sentence) < 0.25 and _token_f1(text, mapped_sentence) < 0.30
        ):
            reason = "unsupported_claim"
        if reason:
            discard_reasons.append(reason)
            warnings.append(reason)
            continue
        kept.append(claim)
    factual_sentences = [item for item in source_sentences if not item.endswith("?")]
    if len(extraction.claims) > max(4, 4 * len(factual_sentences)):
        warnings.append("suspicious_claim_count")
    return GroundingResult(
        kept,
        tuple(sorted(set(warnings))),
        len(discard_reasons),
        tuple(discard_reasons),
    )
