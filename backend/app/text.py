import html
import re
from html.parser import HTMLParser

STOP = set(
    "a an the is was were are of in on at to for and or it its has have had be by with as from".split()
)


class PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def plain(text: str) -> str:
    parser = PlainText()
    parser.feed(text)
    return re.sub(r"\s+", " ", html.unescape(" ".join(parser.parts))).strip()


def tokens(text: str) -> set[str]:
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower())
    return set(re.findall(r"[a-z]+|\d+(?:\.\d+)?", text)) - STOP


def overlap(claim: str, passage: str) -> float:
    words = tokens(claim)
    return len(words & tokens(passage)) / max(1, len(words))


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def looks_factual(text: str) -> bool:
    lower = text.lower().strip()
    if lower.endswith("?") or re.match(r"^(i think|in my opinion|imagine|please|hello|hi\b)", lower):
        return False
    return bool(
        re.search(
            r"\b(is|are|was|were|has|have|had|born|won|opened|walked|contains|costs|weighs)\b|\d", lower
        )
    )


def coverage(answer: str, claims: list[str]) -> tuple[float, bool]:
    # ponytail: English lexical coverage misses paraphrases; warning only, never a truth signal.
    candidates = [s for s in sentences(answer) if looks_factual(s)]
    if not candidates:
        return 1.0, False

    def matches(sentence: str, claim: str) -> bool:
        sentence_numbers = {t for t in tokens(sentence) if t[0].isdigit()}
        claim_numbers = {t for t in tokens(claim) if t[0].isdigit()}
        negation = r"\b(no|not|never|neither|without)\b|n['’]t\b"
        same_polarity = bool(re.search(negation, sentence.lower())) == bool(
            re.search(negation, claim.lower())
        )
        return overlap(sentence, claim) >= 0.7 and sentence_numbers <= claim_numbers and same_polarity

    represented = sum(any(matches(s, c) for c in claims) for s in candidates)
    ratio = represented / len(candidates)
    return ratio, ratio < 0.85
