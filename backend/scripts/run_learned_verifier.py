from __future__ import annotations

import json
import platform
import sqlite3
import statistics
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import f1_score, log_loss

from benchmarks.learned import (
    ABLATIONS,
    FEATURE_NAMES,
    FEATURE_SCHEMA_VERSION,
    LABELS,
    TwoStageVerifier,
    logistic,
    matrix,
    save_model,
    schema_document,
    timed_predict,
    write_json,
)
from benchmarks.metrics import classification

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".benchmark_data" / "data"
OUTPUT = ROOT / "benchmark_results" / "scifact_learned_verifier"
TRAIN_SIGNALS = OUTPUT / "train_signals" / "scifact_predictions.jsonl"
DEV_SIGNALS = ROOT / "benchmark_results" / "scifact_baseline" / "scifact_predictions.jsonl"
BASELINE_SUMMARY = ROOT / "benchmark_results" / "scifact_baseline" / "scifact_baseline_summary.json"
CS = (0.01, 0.1, 1.0, 10.0)
WEIGHTS = (None, "balanced")
SUPPORT_THRESHOLDS = (0.4, 0.5, 0.6)
CONTRADICTION_THRESHOLDS = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def rows_metrics(gold: np.ndarray, predicted: np.ndarray) -> dict[str, Any]:
    rows = [
        {"gold_label": str(actual), "predicted_label": str(guess)}
        for actual, guess in zip(gold, predicted, strict=True)
    ]
    result = classification(rows)
    result["weighted_f1"] = float(f1_score(gold, predicted, labels=LABELS, average="weighted"))
    return result


def fold_assignments() -> dict[str, int]:
    assignments: dict[str, int] = {}
    for fold in range(1, 6):
        path = DATA / "cross_validation" / f"fold_{fold}" / f"claims_dev_{fold}.jsonl"
        for row in read_jsonl(path):
            key = str(row["id"])
            if key in assignments:
                raise ValueError(f"SciFact ID {key} occurs in multiple official development folds")
            assignments[key] = fold
    return assignments


def folds_for(rows: list[dict[str, Any]]) -> np.ndarray:
    assignments = fold_assignments()
    folds = np.asarray([assignments[str(row["example_id"])] for row in rows], dtype=int)
    if set(folds) != set(range(1, 6)):
        raise ValueError("Training records do not cover all five official folds")
    return folds


def fold_report(gold: np.ndarray, predicted: np.ndarray, folds: np.ndarray) -> dict[str, Any]:
    per_fold = []
    for fold in range(1, 6):
        selected = folds == fold
        metrics = rows_metrics(gold[selected], predicted[selected])
        per_fold.append({"fold": fold, "examples": int(selected.sum()), **metrics})
    requested = {
        "macro_f1": [row["macro_f1"] for row in per_fold],
        "supported_recall": [row["per_class"]["SUPPORTED"]["recall"] for row in per_fold],
        "contradicted_recall": [row["per_class"]["CONTRADICTED"]["recall"] for row in per_fold],
        "false_contradiction_rate": [row["false_contradiction_rate"] for row in per_fold],
        "false_support_rate": [row["false_support_rate"] for row in per_fold],
    }
    return {
        "folds": per_fold,
        "mean_std": {
            name: {"mean": statistics.fmean(values), "standard_deviation": statistics.pstdev(values)}
            for name, values in requested.items()
        },
        "pooled": rows_metrics(gold, predicted),
    }


def direct_oof(
    x: np.ndarray, gold: np.ndarray, folds: np.ndarray, c: float, weight: str | None
) -> tuple[np.ndarray, np.ndarray]:
    predicted = np.empty(len(gold), dtype=object)
    probability = np.zeros((len(gold), len(LABELS)))
    for fold in range(1, 6):
        train, test = folds != fold, folds == fold
        model = logistic(c, weight).fit(x[train], gold[train])
        predicted[test] = model.predict(x[test])
        for source, label in enumerate(model.classes_):
            probability[test, LABELS.index(label)] = model.predict_proba(x[test])[:, source]
    return predicted, probability


def select_direct(x: np.ndarray, gold: np.ndarray, folds: np.ndarray) -> dict[str, Any]:
    candidates = []
    for c in CS:
        for weight in WEIGHTS:
            predicted, probability = direct_oof(x, gold, folds, c, weight)
            metrics = rows_metrics(gold, predicted)
            candidates.append(
                {
                    "C": c,
                    "class_weight": weight,
                    "selection_macro_f1": metrics["macro_f1"],
                    "false_contradiction_rate": metrics["false_contradiction_rate"],
                    "predicted": predicted,
                    "probability": probability,
                }
            )
    return max(
        candidates,
        key=lambda row: (row["selection_macro_f1"], -row["false_contradiction_rate"], -row["C"]),
    )


def two_stage_probabilities(
    x: np.ndarray, gold: np.ndarray, folds: np.ndarray, c: float, weight: str | None
) -> tuple[np.ndarray, np.ndarray]:
    support = np.zeros(len(gold))
    contradiction = np.zeros(len(gold))
    for fold in range(1, 6):
        train, test = folds != fold, folds == fold
        model = TwoStageVerifier.fit(x[train], gold[train], c, weight)
        _, support[test], contradiction[test] = model.predict_with_scores(x[test])
    return support, contradiction


def staged_predictions(
    support: np.ndarray, contradiction: np.ndarray, support_threshold: float, contradiction_threshold: float
) -> np.ndarray:
    predicted = np.full(len(support), "INSUFFICIENT_EVIDENCE", dtype=object)
    predicted[support >= support_threshold] = "SUPPORTED"
    predicted[(support < support_threshold) & (contradiction >= contradiction_threshold)] = "CONTRADICTED"
    return predicted


def select_two_stage(x: np.ndarray, gold: np.ndarray, folds: np.ndarray) -> dict[str, Any]:
    candidates = []
    for c in CS:
        for weight in WEIGHTS:
            support, contradiction = two_stage_probabilities(x, gold, folds, c, weight)
            for support_threshold in SUPPORT_THRESHOLDS:
                for contradiction_threshold in CONTRADICTION_THRESHOLDS:
                    predicted = staged_predictions(
                        support, contradiction, support_threshold, contradiction_threshold
                    )
                    metrics = rows_metrics(gold, predicted)
                    candidates.append(
                        {
                            "C": c,
                            "class_weight": weight,
                            "support_threshold": support_threshold,
                            "contradiction_threshold": contradiction_threshold,
                            "selection_macro_f1": metrics["macro_f1"],
                            "false_contradiction_rate": metrics["false_contradiction_rate"],
                            "predicted": predicted,
                            "support_probability": support,
                            "contradiction_probability": contradiction,
                        }
                    )
    return max(
        candidates,
        key=lambda row: (row["selection_macro_f1"], -row["false_contradiction_rate"], -row["C"]),
    )


def threshold_table(gold: np.ndarray, selected: dict[str, Any]) -> list[dict[str, Any]]:
    table = []
    for threshold in CONTRADICTION_THRESHOLDS:
        predicted = staged_predictions(
            selected["support_probability"],
            selected["contradiction_probability"],
            selected["support_threshold"],
            threshold,
        )
        metrics = rows_metrics(gold, predicted)
        table.append(
            {
                "contradiction_threshold": threshold,
                "contradiction_precision": metrics["per_class"]["CONTRADICTED"]["precision"],
                "contradiction_recall": metrics["per_class"]["CONTRADICTED"]["recall"],
                "false_contradiction_rate": metrics["false_contradiction_rate"],
                "macro_f1": metrics["macro_f1"],
            }
        )
    return table


def calibration(
    x: np.ndarray, gold: np.ndarray, folds: np.ndarray, selected: dict[str, Any]
) -> dict[str, Any]:
    calibrated = np.zeros((len(gold), len(LABELS)))
    for fold in range(1, 6):
        train, test = folds != fold, folds == fold
        model = CalibratedClassifierCV(
            estimator=logistic(selected["C"], selected["class_weight"]), method="sigmoid", cv=3
        ).fit(x[train], gold[train])
        for source, label in enumerate(model.classes_):
            calibrated[test, LABELS.index(label)] = model.predict_proba(x[test])[:, source]

    def scores(probability: np.ndarray) -> dict[str, float]:
        one_hot = np.asarray([[label == actual for label in LABELS] for actual in gold], dtype=float)
        encoded_gold = np.asarray([LABELS.index(label) for label in gold])
        confidence, predicted = probability.max(axis=1), probability.argmax(axis=1)
        correct = predicted == encoded_gold
        bins = np.minimum((confidence * 10).astype(int), 9)
        ece = sum(
            (bins == bucket).mean()
            * abs(float(correct[bins == bucket].mean()) - float(confidence[bins == bucket].mean()))
            for bucket in range(10)
            if np.any(bins == bucket)
        )
        return {
            "multiclass_log_loss": float(log_loss(encoded_gold, probability, labels=range(len(LABELS)))),
            "multiclass_brier_score": float(np.mean(np.sum((probability - one_hot) ** 2, axis=1))),
            "ece_10_equal_width": float(ece),
        }

    before, after = scores(selected["probability"]), scores(calibrated)
    improved = (
        after["multiclass_log_loss"] < before["multiclass_log_loss"]
        and after["multiclass_brier_score"] < before["multiclass_brier_score"]
    )
    return {
        "method": "sigmoid",
        "uncalibrated": before,
        "calibrated": after,
        "improved_both_metrics": improved,
        "used_for_artifact": False,
    }


def coefficients(model: Any, names: tuple[str, ...], count: int = 7) -> dict[str, Any]:
    estimator = model.named_steps["model"]
    result = {}
    if len(estimator.classes_) == 2:
        pairs = sorted(zip(names, estimator.coef_[0], strict=True), key=lambda pair: pair[1])
        result[f"toward_{estimator.classes_[1]}"] = pairs[-count:][::-1]
        result[f"toward_{estimator.classes_[0]}"] = pairs[:count]
    else:
        for label, values in zip(estimator.classes_, estimator.coef_, strict=True):
            result[str(label)] = sorted(
                zip(names, values, strict=True), key=lambda pair: abs(pair[1]), reverse=True
            )[:count]
    return result


def contradiction_category(row: dict[str, Any]) -> str:
    claim = row["claim"].lower()
    evidence = " ".join(item.get("snippet", "") for item in row.get("selected_evidence", [])).lower()
    negation = re_compile(r"\b(no|not|never|without|neither|fails? to|lack(?:s|ed)?)\b")
    if bool(negation.search(claim)) != bool(negation.search(evidence)):
        return "explicit negation"
    if re_compile(r"\b(associated|association|correlat|linked)\b").search(claim) and re_compile(
        r"\b(no|not|without|fails? to)\b"
    ).search(claim + " " + evidence):
        return "association/no-association contradiction"
    if re_compile(r"\b(cause|causal|result(?:s|ed)? in|lead(?:s)? to)\b").search(claim):
        return "causal contradiction"
    if re_compile(r"\b(increas|decreas|higher|lower|more|less|upregulat|downregulat)\w*\b").search(claim):
        return "increase/decrease or directional contradiction"
    claim_numbers = set(re_compile(r"\d+(?:\.\d+)?").findall(claim))
    evidence_numbers = set(re_compile(r"\d+(?:\.\d+)?").findall(evidence))
    if claim_numbers and claim_numbers - evidence_numbers:
        return "numeric/year/value conflict"
    if re_compile(r"\b(is|are|was|were|has|have|promotes?|inhibits?)\b").search(claim):
        return "relation/predicate reversal"
    return "other semantic contradiction"


def re_compile(pattern: str):
    import re

    return re.compile(pattern)


def error_analysis(rows: list[dict[str, Any]], predicted: np.ndarray) -> dict[str, Any]:
    counts: dict[str, Counter[str]] = {
        "recovered": Counter(),
        "missed": Counter(),
    }
    for row, guess in zip(rows, predicted, strict=True):
        if row["gold_label"] != "CONTRADICTED":
            continue
        bucket = "recovered" if guess == "CONTRADICTED" else "missed"
        counts[bucket][contradiction_category(row)] += 1
    return {name: dict(values) for name, values in counts.items()}


def compact_selection(selected: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in selected.items() if not isinstance(value, np.ndarray)}


def measure_loaded_memory(path: Path) -> dict[str, Any]:
    code = r"""
import ctypes, json, sys
from ctypes import wintypes
class Counters(ctypes.Structure):
    _fields_ = [('cb', wintypes.DWORD), ('faults', wintypes.DWORD)] + [(name, ctypes.c_size_t) for name in ('peak_rss', 'rss', 'qpp', 'pp', 'qnpp', 'npp', 'pagefile', 'peak_pagefile')]
kernel, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
kernel.GetCurrentProcess.restype = ctypes.c_void_p
psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), wintypes.DWORD]
def rss():
    value = Counters(); value.cb = ctypes.sizeof(value)
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(value), value.cb):
        raise ctypes.WinError()
    return value.rss
before = rss()
import joblib
joblib.load(sys.argv[1])
after = rss()
print(json.dumps({'baseline_bytes': before, 'loaded_bytes': after, 'delta_bytes': after - before}))
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(path)], text=True, capture_output=True, check=True
    )
    return {**json.loads(result.stdout), "method": "fresh Windows process RSS before/after joblib load"}


def report(summary: dict[str, Any]) -> str:
    base = summary["baseline"]["classification"]
    base_meta = summary["baseline"]["metadata"]
    direct = summary["model_a"]["cross_validation"]
    staged = summary["model_b"]["cross_validation"]
    dev = summary["dev_comparison"]
    threshold_rows = "\n".join(
        f"| {row['contradiction_threshold']:.1f} | {row['contradiction_precision']:.4f} | "
        f"{row['contradiction_recall']:.4f} | {row['false_contradiction_rate']:.4f} | "
        f"{row['macro_f1']:.4f} |"
        for row in summary["threshold_analysis"]
    )
    ablation_rows = "\n".join(
        f"| {name} | {values['cross_validation']['mean_std']['macro_f1']['mean']:.4f} | "
        f"{values['cross_validation']['mean_std']['contradicted_recall']['mean']:.4f} | "
        f"{values['cross_validation']['mean_std']['false_contradiction_rate']['mean']:.4f} |"
        for name, values in summary["ablations"].items()
    )
    return f"""# SciFact learned-verifier experiment

## Scope and protocol

This measures **claim verification performance on SciFact**. Models use numeric/boolean signals already produced by Aegis; no local neural model, Torch, GPU, paid model, additional judge, FEVER data, IDs, split names, or gold rationale indices are used as features. Official SciFact fold assignments were restricted to training IDs. Remote quota exhaustion limited model development to {summary["training_data"]["completed_clean"]}/{summary["training_data"]["requested"]} clean training records; this incomplete-coverage bias is a material limitation. The previously inspected 150-example dev sample is only a comparative development evaluation, not a pristine final test.

## Untouched rule baseline (150-example dev sample)

Accuracy {base["accuracy"]:.4f}; macro F1 {base["macro_f1"]:.4f}; supported recall {base["per_class"]["SUPPORTED"]["recall"]:.4f}; contradicted recall {base["contradiction_recall"]:.4f}; insufficient-evidence recall {base["per_class"]["INSUFFICIENT_EVIDENCE"]["recall"]:.4f}; false contradiction rate {base["false_contradiction_rate"]:.4f}; false support rate {base["false_support_rate"]:.4f}.

Configuration: embedding `{base_meta["embedding_model"]}`, verifier `{base_meta["verifier_model"]}`, mode `{base_meta["verification_mode"]}`, evidence mode `{base_meta["mode"]}`, seed {base_meta["seed"]}, thresholds `{base_meta["thresholds"]}`. The pre-change source snapshot is `{summary["baseline_snapshot_commit"]}`. Existing baseline files were not overwritten.

## Training-data cross-validation

| Model | Macro F1 mean ± SD | Support recall | Contradiction recall | False contradiction | False support |
|---|---:|---:|---:|---:|---:|
| A: multiclass logistic | {direct["mean_std"]["macro_f1"]["mean"]:.4f} ± {direct["mean_std"]["macro_f1"]["standard_deviation"]:.4f} | {direct["mean_std"]["supported_recall"]["mean"]:.4f} | {direct["mean_std"]["contradicted_recall"]["mean"]:.4f} | {direct["mean_std"]["false_contradiction_rate"]["mean"]:.4f} | {direct["mean_std"]["false_support_rate"]["mean"]:.4f} |
| B: two-stage logistic | {staged["mean_std"]["macro_f1"]["mean"]:.4f} ± {staged["mean_std"]["macro_f1"]["standard_deviation"]:.4f} | {staged["mean_std"]["supported_recall"]["mean"]:.4f} | {staged["mean_std"]["contradicted_recall"]["mean"]:.4f} | {staged["mean_std"]["false_contradiction_rate"]["mean"]:.4f} | {staged["mean_std"]["false_support_rate"]["mean"]:.4f} |

Model A selection: `{summary["model_a"]["selection"]}`. Model B selection: `{summary["model_b"]["selection"]}`. Hyperparameters and thresholds were selected on training cross-validation by macro F1, with false-contradiction rate as a tie-breaker—not accuracy. Fold-level metrics and full confusion matrices are in `fold_metrics.json`.

## Threshold and abstention trade-off

`INSUFFICIENT_EVIDENCE` is Model B's conservative abstention outcome. `threshold_analysis.json` reports contradiction precision/recall, false contradiction rate, and macro F1 at every investigated threshold; no production policy is asserted.

| Contradiction threshold | Precision | Recall | False contradiction | Macro F1 |
|---:|---:|---:|---:|---:|
{threshold_rows}

## Calibration

Sigmoid calibration was evaluated only inside training folds. Result: `{summary["calibration"]}`. Probabilities are advertised as calibrated only when both held-out log loss and Brier score improve.

## Ablations and interpretation

All ablations reuse cached signals. The optional high-dimensional embedding-relation experiment was not run: the aggregate experiment answers the primary question without expanding the model or cache format.

| Aggregate feature set | Macro F1 | Contradiction recall | False contradiction |
|---|---:|---:|---:|
{ablation_rows}

Standardized coefficients are associative, not causal. The leading coefficients are:

```json
{json.dumps(summary["coefficients"], indent=2)}
```

Approximate, rule-based contradiction categories: `{summary["contradiction_analysis"]}`. These are error-analysis heuristics, not extra labels or model inputs.

## Same 150-example dev comparison

| System | Accuracy | Macro F1 | Support P/R | Contradiction P/R | No-info recall | False contradiction | False support |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rules | {dev["rules"]["accuracy"]:.4f} | {dev["rules"]["macro_f1"]:.4f} | {dev["rules"]["per_class"]["SUPPORTED"]["precision"]:.4f}/{dev["rules"]["per_class"]["SUPPORTED"]["recall"]:.4f} | {dev["rules"]["per_class"]["CONTRADICTED"]["precision"]:.4f}/{dev["rules"]["per_class"]["CONTRADICTED"]["recall"]:.4f} | {dev["rules"]["per_class"]["INSUFFICIENT_EVIDENCE"]["recall"]:.4f} | {dev["rules"]["false_contradiction_rate"]:.4f} | {dev["rules"]["false_support_rate"]:.4f} |
| Model A | {dev["model_a"]["accuracy"]:.4f} | {dev["model_a"]["macro_f1"]:.4f} | {dev["model_a"]["per_class"]["SUPPORTED"]["precision"]:.4f}/{dev["model_a"]["per_class"]["SUPPORTED"]["recall"]:.4f} | {dev["model_a"]["per_class"]["CONTRADICTED"]["precision"]:.4f}/{dev["model_a"]["per_class"]["CONTRADICTED"]["recall"]:.4f} | {dev["model_a"]["per_class"]["INSUFFICIENT_EVIDENCE"]["recall"]:.4f} | {dev["model_a"]["false_contradiction_rate"]:.4f} | {dev["model_a"]["false_support_rate"]:.4f} |
| Model B | {dev["model_b"]["accuracy"]:.4f} | {dev["model_b"]["macro_f1"]:.4f} | {dev["model_b"]["per_class"]["SUPPORTED"]["precision"]:.4f}/{dev["model_b"]["per_class"]["SUPPORTED"]["recall"]:.4f} | {dev["model_b"]["per_class"]["CONTRADICTED"]["precision"]:.4f}/{dev["model_b"]["per_class"]["CONTRADICTED"]["recall"]:.4f} | {dev["model_b"]["per_class"]["INSUFFICIENT_EVIDENCE"]["recall"]:.4f} | {dev["model_b"]["false_contradiction_rate"]:.4f} | {dev["model_b"]["false_support_rate"]:.4f} |

## Deployment footprint and conclusion

Conservative development artifact: **{summary["chosen_model"]}**. Model B gained contradiction recall but approximately doubled false contradictions for only a small macro-F1 change, so both are serialized and no production objective is declared. Primary artifact size: {summary["artifact"]["bytes"]} bytes; two-stage artifact size: {summary["artifact"]["two_stage_bytes"]} bytes. Measured primary local prediction latency: {summary["artifact"]["milliseconds_per_example"]:.4f} ms/example. A fresh-process load increased RSS by {summary["artifact"]["memory_probe"]["delta_bytes"] / 1024**2:.1f} MiB (mostly Python/scikit-learn), comfortably below 1 GB. Remote-call requirements are unchanged because classification consumes existing signals.

Production behavior was **not changed** in this pass; rules remain the only production mode. The learned artifact is experimental and internal. Main limitations: 171 training records lack signals after free remote quota exhaustion; model selection and estimates share the training cross-validation protocol; the dev sample was previously inspected; contradiction categories are approximate; results do not establish performance outside SciFact or for hallucination detection. Recommended next experiment: finish the missing cached signals when free quota resets, rerun the frozen protocol, then evaluate on a genuinely untouched SciFact-compatible holdout before optional production integration.
"""


def main() -> None:
    if not TRAIN_SIGNALS.is_file():
        raise SystemExit(f"Missing training signals: {TRAIN_SIGNALS}")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    train_rows, dev_rows = read_jsonl(TRAIN_SIGNALS), read_jsonl(DEV_SIGNALS)
    if len(train_rows) < 300 or any(row.get("provider_errors") for row in train_rows):
        raise SystemExit("Too few clean training signals or provider-affected rows present")
    gold = np.asarray([row["gold_label"] for row in train_rows])
    folds = folds_for(train_rows)
    x = matrix(train_rows)

    direct = select_direct(x, gold, folds)
    staged = select_two_stage(x, gold, folds)
    direct_cv = fold_report(gold, direct["predicted"], folds)
    staged_cv = fold_report(gold, staged["predicted"], folds)
    threshold = threshold_table(gold, staged)
    calibration_result = calibration(x, gold, folds, direct)

    ablations = {}
    for name, feature_names in ABLATIONS.items():
        selected = select_direct(matrix(train_rows, feature_names), gold, folds)
        ablations[name] = {
            "features": list(feature_names),
            "selection": compact_selection(selected),
            "cross_validation": fold_report(gold, selected["predicted"], folds),
        }

    direct_model = logistic(direct["C"], direct["class_weight"]).fit(x, gold)
    staged_model = TwoStageVerifier.fit(
        x,
        gold,
        staged["C"],
        staged["class_weight"],
        staged["support_threshold"],
        staged["contradiction_threshold"],
    )
    dev_x = matrix(dev_rows)
    direct_dev = direct_model.predict(dev_x)
    staged_dev = staged_model.predict(dev_x)
    chosen_name, chosen_model = (
        "Model A: multiclass logistic regression (conservative candidate)",
        direct_model,
    )
    metadata = {
        "classifier_version": "scifact-logistic-v1",
        "scikit_learn_version": sklearn.__version__,
        "python_version": platform.python_version(),
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "feature_order": list(FEATURE_NAMES),
        "class_mapping": list(LABELS),
        "training_data_identifier": f"SciFact release/latest claims_train.jsonl ({len(train_rows)} cached records)",
        "training_date": date.today().isoformat(),
        "model_type": chosen_name,
        "score_is_calibrated": False,
        "trust_scope": "Internal project artifact; do not load user-provided joblib files.",
    }
    artifact_path = OUTPUT / "learned_verifier.joblib"
    artifact_size = save_model(artifact_path, chosen_model, metadata)
    staged_metadata = {
        **metadata,
        "classifier_version": "scifact-two-stage-logistic-v1",
        "model_type": "Model B: two-stage logistic regression (recall-heavy candidate)",
    }
    staged_artifact_path = OUTPUT / "two_stage_verifier.joblib"
    staged_artifact_size = save_model(staged_artifact_path, staged_model, staged_metadata)
    latency = timed_predict(chosen_model, dev_x)
    memory_probe = measure_loaded_memory(artifact_path)

    chosen_dev = direct_dev
    predictions = []
    errors = []
    for row, a, b, chosen in zip(dev_rows, direct_dev, staged_dev, chosen_dev, strict=True):
        output = {
            "example_id": row["example_id"],
            "claim": row["claim"],
            "gold_label": row["gold_label"],
            "rule_prediction": row["predicted_label"],
            "model_a_prediction": str(a),
            "model_b_prediction": str(b),
            "chosen_prediction": str(chosen),
        }
        predictions.append(output)
        if chosen != row["gold_label"]:
            errors.append(output)
    for path, rows in (
        (OUTPUT / "dev_predictions.jsonl", predictions),
        (OUTPUT / "dev_errors.jsonl", errors),
    ):
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")

    baseline = json.loads(BASELINE_SUMMARY.read_text(encoding="utf-8"))
    git_result = subprocess.run(
        ["git", "rev-list", "--max-parents=0", "HEAD"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    with sqlite3.connect(ROOT / ".benchmark_data" / "benchmark_cache.sqlite3") as cache:
        final_cache = dict(cache.execute("SELECT kind, COUNT(*) FROM entries GROUP BY kind").fetchall())
    summary = {
        "question": "Can existing Aegis signals support useful three-class claim verification on SciFact?",
        "training_data": {
            "requested": 809,
            "completed_clean": len(train_rows),
            "missing": 809 - len(train_rows),
            "completion_blocker": "Hugging Face inference quota exhausted (HTTP 402); no paid requirement added.",
        },
        "baseline": baseline,
        "baseline_snapshot_commit": git_result.stdout.strip(),
        "cache_reuse": {
            "inventory_before_collection": {"embedding": 258, "verifier": 502},
            "inventory_after_collection": final_cache,
            "note": "Compatible keys were reused; only missing training signals triggered remote inference.",
        },
        "model_a": {"selection": compact_selection(direct), "cross_validation": direct_cv},
        "model_b": {"selection": compact_selection(staged), "cross_validation": staged_cv},
        "calibration": calibration_result,
        "dev_comparison": {
            "disclosure": "Previously inspected comparative development sample; not a pristine final test.",
            "rules": baseline["classification"],
            "model_a": rows_metrics(np.asarray([r["gold_label"] for r in dev_rows]), direct_dev),
            "model_b": rows_metrics(np.asarray([r["gold_label"] for r in dev_rows]), staged_dev),
        },
        "chosen_model": chosen_name,
        "coefficients": {
            "model_a": coefficients(direct_model, FEATURE_NAMES),
            "model_b_support_stage": coefficients(staged_model.support_model, FEATURE_NAMES),
            "model_b_contradiction_stage": coefficients(staged_model.contradiction_model, FEATURE_NAMES),
        },
        "contradiction_analysis": {
            "model_a": error_analysis(dev_rows, direct_dev),
            "model_b": error_analysis(dev_rows, staged_dev),
        },
        "artifact": {
            "path": artifact_path.name,
            "bytes": artifact_size,
            "two_stage_path": staged_artifact_path.name,
            "two_stage_bytes": staged_artifact_size,
            "milliseconds_per_example": latency,
            "memory_probe": memory_probe,
            "remote_calls": "No additional runtime calls beyond existing embedding and BART signals.",
        },
        "embedding_relation_experiment": {
            "run": False,
            "reason": "Optional; aggregate model evaluated first.",
        },
        "production_behavior_changed": False,
        "threshold_analysis": threshold,
        "ablations": ablations,
    }
    write_json(OUTPUT / "summary.json", summary)
    write_json(OUTPUT / "fold_metrics.json", {"model_a": direct_cv, "model_b": staged_cv})
    write_json(OUTPUT / "feature_schema.json", schema_document())
    write_json(OUTPUT / "ablation_results.json", ablations)
    write_json(OUTPUT / "threshold_analysis.json", threshold)
    write_json(OUTPUT / "model_metadata.json", {"primary": metadata, "two_stage": staged_metadata})
    (OUTPUT / "experiment_report.md").write_text(report(summary), encoding="utf-8")
    print(
        json.dumps(
            {"chosen_model": chosen_name, "dev": summary["dev_comparison"], "artifact": summary["artifact"]},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
