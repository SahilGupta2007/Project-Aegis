import re
from decimal import Decimal

from app.schemas import Mismatches
from app.text import overlap, sentences, tokens

NUMBER = r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?!\w|\.\d)"
MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
DATE = rf"\b(?:\d{{4}}-\d{{2}}-\d{{2}}|{MONTH}\s+\d{{1,2}}(?:,?\s+\d{{4}})?|\d{{1,2}}\s+{MONTH}(?:\s+\d{{4}})?)\b"
UNITS = r"\b(km|kilometers?|metres?|meters?|miles?|kg|kilograms?|grams?|pounds?|litres?|liters?|seconds?|hours?|\u00b0c|\u00b0f)\b"
UNIT_ALIASES = {
    "kilometer": "km",
    "kilometers": "km",
    "metre": "m",
    "metres": "m",
    "meter": "m",
    "meters": "m",
    "mile": "mile",
    "miles": "mile",
    "kilogram": "kg",
    "kilograms": "kg",
    "gram": "g",
    "grams": "g",
    "pound": "lb",
    "pounds": "lb",
    "litre": "l",
    "litres": "l",
    "liter": "l",
    "liters": "l",
    "second": "s",
    "seconds": "s",
    "hour": "h",
    "hours": "h",
}


def numbers(text: str) -> set[Decimal]:
    return {Decimal(s.replace(",", "")) for s in re.findall(NUMBER, text)}


def conflict(left: set, right: set) -> bool:
    # Absence is not disagreement. Avoid comparing multi-value lists with uncertain alignment.
    return len(left) == len(right) == 1 and left != right


def decimal_values(pattern: str, text: str) -> set[Decimal]:
    return {Decimal(value.replace(",", "")) for value in re.findall(pattern, text, re.I)}


def units(text: str) -> set[str]:
    return {UNIT_ALIASES.get(value.lower(), value.lower()) for value in re.findall(UNITS, text, re.I)}


def comparison_frame(text: str) -> list[str]:
    text = re.sub(NUMBER, " value ", text.lower())
    text = re.sub(r"\b(?:did|does|do|not)\b|n't\b|n\u2019t\b", " ", text)
    words = re.findall(r"[a-z]+", text)
    # Only regular past tense and unit aliases; no general relation/entity inference.
    return [
        UNIT_ALIASES.get(word, word[:-2] if word.endswith("ed") and not word.endswith("eed") else word)
        for word in words
        if word not in {"the", "a", "an"}
    ]


def strong_conflict(claim: str, evidence: str) -> bool:
    """Promote only aligned single-value or simple polarity conflicts, never broad flags."""
    for passage in sentences(evidence):
        if set(re.findall(r"[$\u20ac\u00a3\u20b9]", claim)) != set(
            re.findall(r"[$\u20ac\u00a3\u20b9]", passage)
        ):
            continue
        if comparison_frame(claim) != comparison_frame(passage):
            continue
        if len(tokens(re.sub(NUMBER, "", claim))) < 2:
            continue
        if re.search(
            r"\b(and|or|but|if|may|might|about|approximately|least|most)\b", claim + " " + passage, re.I
        ):
            continue
        left, right = numbers(claim), numbers(passage)
        neg = r"\bnot\b|n['\u2019]t\b"
        a, b = bool(re.search(neg, claim, re.I)), bool(re.search(neg, passage, re.I))
        if conflict(left, right) and not a and not b:
            return True
        if a != b and left == right and len(left) <= 1:
            return True
    return False


def check(claim: str, evidence: str) -> Mismatches:
    best = max(sentences(evidence), key=lambda s: overlap(claim, s), default="")
    topic_claim = re.sub(NUMBER, "", claim)
    topic_evidence = re.sub(NUMBER, "", best)
    if max(overlap(claim, best), overlap(topic_claim, topic_evidence)) < 0.55 and not strong_conflict(
        claim, best
    ):
        return Mismatches()
    a, b = claim.lower(), best.lower()
    ca, cb = numbers(a), numbers(b)
    numeric = conflict(ca, cb)
    years = conflict(
        set(re.findall(r"\b(?:1[0-9]|20|21)\d{2}\b", a)), set(re.findall(r"\b(?:1[0-9]|20|21)\d{2}\b", b))
    )
    dates = conflict(set(re.findall(DATE, a, re.I)), set(re.findall(DATE, b, re.I)))
    percent = conflict(
        decimal_values(rf"({NUMBER})\s*(?:%|percent\b)", a),
        decimal_values(rf"({NUMBER})\s*(?:%|percent\b)", b),
    )

    def currencies(text: str) -> set[tuple[str, Decimal]]:
        return {
            (symbol, Decimal(value.replace(",", "")))
            for symbol, value in re.findall(rf"([$\u20ac\u00a3\u20b9])\s*({NUMBER})", text)
        }

    currency = conflict(currencies(a), currencies(b))
    neg = r"\b(no|not|never|neither|without)\b|n['\u2019]t\b"

    def entities(text: str) -> set[str]:
        return set(re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b", text))

    return Mismatches(
        numeric_mismatch=numeric,
        year_mismatch=years,
        date_mismatch=years or dates,
        integer_mismatch=numeric and all(n == n.to_integral() for n in ca | cb),
        decimal_mismatch=numeric and any(n != n.to_integral() for n in ca | cb),
        percentage_mismatch=percent,
        currency_mismatch=currency,
        negation_mismatch=bool(re.search(neg, a)) != bool(re.search(neg, b)),
        entity_mismatch=conflict(entities(claim), entities(best)),
        unit_mismatch=conflict(units(a), units(b)),
    )
