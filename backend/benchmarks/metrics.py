from __future__ import annotations

import math
import statistics
from collections import Counter
from typing import Iterable

CLASSES = ("SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE")


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] if low == high else ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def summary(values: Iterable[float]) -> dict[str, float | int | None]:
    data = list(values)
    return {
        "count": len(data),
        "mean": statistics.fmean(data) if data else None,
        "median": statistics.median(data) if data else None,
        "standard_deviation": statistics.pstdev(data) if data else None,
        "p10": percentile(data, 0.10),
        "p25": percentile(data, 0.25),
        "p75": percentile(data, 0.75),
        "p90": percentile(data, 0.90),
        "p95": percentile(data, 0.95),
    }


def classification(records: list[dict]) -> dict:
    matrix = {gold: {pred: 0 for pred in CLASSES} for gold in CLASSES}
    for row in records:
        matrix[row["gold_label"]][row["predicted_label"]] += 1
    per_class = {}
    for label in CLASSES:
        tp = matrix[label][label]
        fp = sum(matrix[gold][label] for gold in CLASSES if gold != label)
        fn = sum(matrix[label][pred] for pred in CLASSES if pred != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "support": sum(matrix[label].values()),
        }
    total = len(records)
    non_contra = sum(row["gold_label"] != "CONTRADICTED" for row in records)
    non_support = sum(row["gold_label"] != "SUPPORTED" for row in records)
    return {
        "accuracy": sum(matrix[label][label] for label in CLASSES) / total if total else 0.0,
        "macro_precision": statistics.fmean(v["precision"] for v in per_class.values()),
        "macro_recall": statistics.fmean(v["recall"] for v in per_class.values()),
        "macro_f1": statistics.fmean(v["f1"] for v in per_class.values()),
        "per_class": per_class,
        "confusion_matrix": matrix,
        "false_contradiction_rate": sum(
            r["gold_label"] != "CONTRADICTED" and r["predicted_label"] == "CONTRADICTED" for r in records
        )
        / non_contra
        if non_contra
        else 0.0,
        "false_support_rate": sum(
            r["gold_label"] != "SUPPORTED" and r["predicted_label"] == "SUPPORTED" for r in records
        )
        / non_support
        if non_support
        else 0.0,
        "contradiction_recall": per_class["CONTRADICTED"]["recall"],
    }


def _roc_auc(labels: list[int], scores: list[float]) -> float | None:
    positives, negatives = sum(labels), len(labels) - sum(labels)
    if not positives or not negatives:
        return None
    wins = 0.0
    for i, positive in enumerate(labels):
        if not positive:
            continue
        for j, negative in enumerate(labels):
            if negative:
                continue
            wins += scores[i] > scores[j]
            wins += 0.5 * (scores[i] == scores[j])
    return wins / (positives * negatives)


def _average_precision(labels: list[int], scores: list[float]) -> float | None:
    positives = sum(labels)
    if not positives:
        return None
    ranked = sorted(zip(scores, labels, strict=True), reverse=True)
    hits = 0
    return (
        sum((hits := hits + label) / rank for rank, (_, label) in enumerate(ranked, 1) if label) / positives
    )


def binary_scores(records: list[dict]) -> dict:
    usable = [r for r in records if r.get("evidence_support_score") is not None]
    labels = [int(r["gold_label"] == "SUPPORTED") for r in usable]
    scores = [r["evidence_support_score"] for r in usable]
    return {
        "count": len(usable),
        "roc_auc": _roc_auc(labels, scores),
        "pr_auc_average_precision": _average_precision(labels, scores),
        "distributions": {
            label: summary(r["evidence_support_score"] for r in usable if r["gold_label"] == label)
            for label in CLASSES
        },
    }


def deterministic_analysis(records: list[dict]) -> dict:
    contradicted = [r for r in records if r["gold_label"] == "CONTRADICTED"]
    categories = Counter(category for row in contradicted for category in row["deterministic_signals"])

    def recall(rows: list[dict]) -> float | None:
        return sum(r["predicted_label"] == "CONTRADICTED" for r in rows) / len(rows) if rows else None

    with_signal = [r for r in contradicted if r["deterministic_conflict"]]
    without_signal = [r for r in contradicted if not r["deterministic_conflict"]]
    return {
        "mismatch_counts": dict(categories),
        "with_explicit_conflict": {"count": len(with_signal), "contradiction_recall": recall(with_signal)},
        "without_explicit_conflict": {
            "count": len(without_signal),
            "contradiction_recall": recall(without_signal),
        },
    }


def latency(records: list[dict]) -> dict:
    return {
        name: summary(float(row["latency_ms"][name]) for row in records)
        for name in ("embedding", "verifier", "local_decision", "total")
    }
