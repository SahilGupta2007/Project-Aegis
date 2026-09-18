"""Train a logistic risk baseline on real labels; evaluate on a separate held-out file.

No artifact is shipped. Scores remain marked uncalibrated: good held-out metrics alone
do not establish calibration under deployment distribution shift.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    precision_recall_fscore_support,
    roc_auc_score,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.research import FEATURE_NAMES, RiskModel, feature_vector, read_rows  # noqa: E402


def dataset(path: str) -> tuple[np.ndarray, np.ndarray]:
    rows = read_rows(path)
    x = np.asarray([feature_vector(row) for row in rows])
    labels = [float(r["label"]) for r in rows]
    if set(labels) != {0, 1}:
        raise ValueError("Both binary classes (human support=0, contradiction=1) are required")
    return x, np.asarray(labels, dtype=int)


def evaluate(y: np.ndarray, scores: np.ndarray) -> dict[str, float]:
    precision, recall, f1, _ = precision_recall_fscore_support(
        y, scores >= 0.5, average="binary", zero_division=0
    )
    ece = 0.0
    bins = np.minimum((scores * 10).astype(int), 9)
    for index in range(10):
        selected = bins == index
        if selected.any():
            ece += selected.mean() * abs(scores[selected].mean() - y[selected].mean())
    return {
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "auroc": float(roc_auc_score(y, scores)),
        "auprc_average_precision": float(average_precision_score(y, scores)),
        "brier_score": float(brier_score_loss(y, scores)),
        "ece_10_equal_width_bins": float(ece),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", required=True)
    parser.add_argument("--validation", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if Path(args.train).resolve() == Path(args.validation).resolve():
        raise ValueError("Training and held-out validation must be separate files")
    x, y = dataset(args.train)
    vx, vy = dataset(args.validation)
    if {tuple(row) for row in x} & {tuple(row) for row in vx}:
        raise ValueError("Exact feature duplicates cross the train/validation boundary")
    model = LogisticRegression(max_iter=2000, random_state=42).fit(x, y)
    metrics = evaluate(vy, model.predict_proba(vx)[:, 1])
    artifact = RiskModel(
        feature_names=FEATURE_NAMES,
        coefficients=model.coef_[0].tolist(),
        intercept=float(model.intercept_[0]),
        training_rows=len(y),
        evaluation_rows=len(vy),
        metrics=metrics,
    )
    Path(args.output).write_text(artifact.model_dump_json(indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
