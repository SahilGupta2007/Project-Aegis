from __future__ import annotations

import re
from difflib import SequenceMatcher

MATCH_THRESHOLD = 0.62
MATCHER_VERSION = "lexical-greedy-v1"


def normalize(text: str) -> str:
    return " ".join(re.findall(r"[a-z]+|\d+(?:\.\d+)?", text.casefold()))


def _tokens(text: str) -> set[str]:
    return set(normalize(text).split())


def token_f1(left: str, right: str) -> float:
    a, b = _tokens(left), _tokens(right)
    if not a or not b:
        return float(a == b)
    precision, recall = len(a & b) / len(a), len(a & b) / len(b)
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def rouge_l(left: str, right: str) -> float:
    a, b = normalize(left).split(), normalize(right).split()
    if not a or not b:
        return float(a == b)
    row = [0] * (len(b) + 1)
    for left_token in a:
        previous = 0
        for index, right_token in enumerate(b, 1):
            saved = row[index]
            row[index] = previous + 1 if left_token == right_token else max(row[index], row[index - 1])
            previous = saved
    precision, recall = row[-1] / len(a), row[-1] / len(b)
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def similarity(left: str, right: str) -> dict[str, float]:
    exact = float(normalize(left) == normalize(right))
    token = token_f1(left, right)
    rouge = rouge_l(left, right)
    character = SequenceMatcher(None, normalize(left), normalize(right)).ratio()
    combined = max(exact, 0.55 * token + 0.25 * rouge + 0.20 * character)
    return {
        "normalized_exact": exact,
        "token_f1": token,
        "rouge_l": rouge,
        "character_similarity": character,
        "score": combined,
    }


def match_claims(gold: list[str], predicted: list[str]) -> dict:
    candidates = [
        (similarity(gold_text, predicted_text)["score"], gold_index, predicted_index)
        for gold_index, gold_text in enumerate(gold)
        for predicted_index, predicted_text in enumerate(predicted)
    ]
    used_gold: set[int] = set()
    used_predicted: set[int] = set()
    matches = []
    for score, gold_index, predicted_index in sorted(candidates, reverse=True):
        if score < MATCH_THRESHOLD or gold_index in used_gold or predicted_index in used_predicted:
            continue
        used_gold.add(gold_index)
        used_predicted.add(predicted_index)
        matches.append(
            {
                "gold_index": gold_index,
                "predicted_index": predicted_index,
                **similarity(gold[gold_index], predicted[predicted_index]),
            }
        )
    return {
        "threshold": MATCH_THRESHOLD,
        "method": "greedy one-to-one assignment over normalized/token/ROUGE-L/character overlap",
        "matches": sorted(matches, key=lambda item: item["gold_index"]),
        "unmatched_gold_indices": sorted(set(range(len(gold))) - used_gold),
        "unmatched_predicted_indices": sorted(set(range(len(predicted))) - used_predicted),
    }
