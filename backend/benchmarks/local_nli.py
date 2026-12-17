"""Independent experimental NLI aggregation; never calls the historical rule verifier."""

from __future__ import annotations

import itertools
import statistics
from dataclasses import asdict

from app.local_nli_policy import Policy, aggregate
from benchmarks.metrics import classification

CLASSES = ("SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE")


def score(rows: list[dict], labels: tuple[str, ...] = CLASSES) -> dict:
    result = classification(rows)
    result["count"] = len(rows)
    result["per_class"] = {label: result["per_class"][label] for label in labels}
    result["confusion_matrix"] = {label: result["confusion_matrix"][label] for label in labels}
    for key in ("precision", "recall", "f1"):
        result[f"macro_{key}"] = statistics.fmean(row[key] for row in result["per_class"].values())
    result["abstention_rate"] = sum(row["predicted_label"] == "INSUFFICIENT_EVIDENCE" for row in rows) / max(
        1, len(rows)
    )
    decisive = [row for row in rows if row["gold_label"] != "INSUFFICIENT_EVIDENCE"]
    result["gold_evidence_abstention_rate"] = sum(
        row["predicted_label"] == "INSUFFICIENT_EVIDENCE" for row in decisive
    ) / max(1, len(decisive))
    return result


def predictions(rows: list[dict], policy: Policy | None) -> list[dict]:
    return [
        {
            "example_id": row["example_id"],
            "gold_label": row["gold_label"],
            "predicted_label": aggregate(row["claim"], row["evidence"], policy)[0],
        }
        for row in rows
    ]


def metrics(rows: list[dict], policy: Policy | None, labels: tuple[str, ...] = CLASSES) -> dict:
    result = score(predictions(rows, policy), labels)
    result["insufficient_evidence_prediction_rate"] = result["abstention_rate"]
    return result


def cost(rows: list[dict], policy: Policy) -> float:
    # Equal weight per gold class: false contradiction 4, false support 2, abstention 1, correct 0.
    losses = {label: [] for label in CLASSES}
    for row in predictions(rows, policy):
        gold, predicted = row["gold_label"], row["predicted_label"]
        loss = (
            0
            if gold == predicted
            else 4
            if predicted == "CONTRADICTED"
            else 2
            if predicted == "SUPPORTED"
            else 1
        )
        losses[gold].append(loss)
    return sum(sum(group) / len(group) for group in losses.values() if group) / sum(
        bool(g) for g in losses.values()
    )


def select_policy(rows: list[dict]) -> tuple[Policy, list[dict]]:
    tradeoff = []
    for entailment, contradiction, relevance in itertools.product(
        (0.6, 0.7, 0.8, 0.9, 0.95), (0.7, 0.8, 0.9, 0.95, 0.98), (0.0, 0.15, 0.3)
    ):
        policy = Policy(entailment, contradiction, relevance)
        tradeoff.append({"policy": asdict(policy), "cost": cost(rows, policy), **metrics(rows, policy)})
    chosen = min(
        tradeoff,
        key=lambda row: (
            row["cost"],
            -row["macro_f1"],
            row["false_contradiction_rate"],
            -row["policy"]["contradiction"],
            -row["policy"]["entailment"],
            -row["policy"]["lexical_relevance"],
        ),
    )
    return Policy(**chosen["policy"]), tradeoff
