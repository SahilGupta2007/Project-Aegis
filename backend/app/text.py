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
            r"\b(is|are|was|were|has|have|had|born|won|opened|walked|contains|costs|weighs)\b|\d",
            lower,
        )
    )


def coverage(answer: str, claims: list[str], user_prompt: str = "") -> tuple[float, bool]:
    # ponytail: English lexical coverage misses paraphrases; warning only, never a truth signal.
    candidates = [sentence for sentence in sentences(answer) if looks_factual(sentence)]
    if not candidates and user_prompt and len(answer.split()) <= 5:
        candidates = [answer.strip()]
    if not candidates:
        return 1.0, False

    def represented(sentence: str) -> bool:
        if re.fullmatch(r"yes[.!]?", sentence, re.I):
            return bool(claims)
        if re.fullmatch(r"no[.!]?", sentence, re.I):
            return any(re.search(r"\b(no|not|never|neither)\b|n['’]t\b", claim, re.I) for claim in claims)
        related = [claim for claim in claims if tokens(sentence) & tokens(claim)]
        combined = " ".join(related)
        sentence_numbers = {token for token in tokens(sentence) if token[0].isdigit()}
        claim_numbers = {token for token in tokens(combined) if token[0].isdigit()}
        negation = r"\b(no|not|never|neither|without)\b|n['’]t\b"
        same_polarity = bool(re.search(negation, sentence, re.I)) == bool(re.search(negation, combined, re.I))
        return overlap(sentence, combined) >= 0.7 and sentence_numbers <= claim_numbers and same_polarity

    represented_count = sum(represented(sentence) for sentence in candidates)
    ratio = represented_count / len(candidates)
    return ratio, ratio < 0.85
