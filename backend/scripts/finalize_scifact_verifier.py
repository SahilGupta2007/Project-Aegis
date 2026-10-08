"""Freeze the completed SciFact learned verifier without changing serving behavior."""

from __future__ import annotations

import hashlib
import json
import platform
from datetime import date
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
import sklearn

from benchmarks.learned import (
    ABLATIONS,
    FEATURE_NAMES,
    FEATURE_SCHEMA_VERSION,
    LABELS,
    ConservativeModelA,
    TwoStageVerifier,
    load_model,
    logistic,
    matrix,
    save_model,
    timed_predict,
    write_json,
)
from benchmarks.scifact import LABELS as DATASET_LABELS
from benchmarks.scifact import load, stratified_sample
from scripts.run_learned_verifier import (
    BASELINE_SUMMARY,
    CONTRADICTION_THRESHOLDS,
    DEV_SIGNALS,
    calibration,
    coefficients,
    compact_selection,
    fold_report,
    folds_for,
    measure_loaded_memory,
    read_jsonl,
    rows_metrics,
    select_direct,
    select_two_stage,
)
from scripts.run_learned_verifier import (
    OUTPUT as PREVIOUS_OUTPUT,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "benchmark_results" / "scifact_final_verifier"
SIGNALS = OUTPUT / "train_signals" / "scifact_predictions.jsonl"
CONTRADICTION_THRESHOLD = 0.7  # Chosen from completed training-fold trade-off, before dev inspection.


def model_a_predictions(predicted: np.ndarray, probabilities: np.ndarray, threshold: float) -> np.ndarray:
    result = predicted.copy()
    result[(result == "CONTRADICTED") & (probabilities[:, LABELS.index("CONTRADICTED")] < threshold)] = (
        "INSUFFICIENT_EVIDENCE"
    )
    return result


def complete_fold_stats(report: dict[str, Any]) -> dict[str, Any]:
    import statistics

    folds = report["folds"]
    names = (
        "accuracy",
        "macro_precision",
        "macro_recall",
        "macro_f1",
        "false_contradiction_rate",
        "false_support_rate",
    )
    result = {}
    for name in names:
        values = [fold[name] for fold in folds]
        result[name] = {
            "mean": statistics.fmean(values),
            "standard_deviation": statistics.pstdev(values),
        }
    result["per_class"] = {
        label: {
            metric: {
                "mean": statistics.fmean(values := [fold["per_class"][label][metric] for fold in folds]),
                "standard_deviation": statistics.pstdev(values),
            }
            for metric in ("precision", "recall", "f1")
        }
        for label in LABELS
    }
    return result


def threshold_tradeoff(gold: np.ndarray, selected: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for threshold in (0.0, *CONTRADICTION_THRESHOLDS):
        predicted = model_a_predictions(selected["predicted"], selected["probability"], threshold)
        metrics = rows_metrics(gold, predicted)
        rows.append(
            {
                "contradiction_threshold": threshold,
                "contradiction_precision": metrics["per_class"]["CONTRADICTED"]["precision"],
                "contradiction_recall": metrics["per_class"]["CONTRADICTED"]["recall"],
                "false_contradiction_rate": metrics["false_contradiction_rate"],
                "macro_f1": metrics["macro_f1"],
                "insufficient_evidence_rate": float(np.mean(predicted == "INSUFFICIENT_EVIDENCE")),
                "selected": threshold == CONTRADICTION_THRESHOLD,
            }
        )
    return rows


def main() -> None:
    rows = read_jsonl(SIGNALS)
    expected = stratified_sample(
        load(ROOT / ".benchmark_data" / "data", "train"), 809, 42, tuple(DATASET_LABELS)
    )
    if (
        len(rows) != 809
        or {row["example_id"] for row in rows} != {record.example_id for record in expected}
        or any(row.get("provider_errors") for row in rows)
    ):
        raise SystemExit("Training signals are incomplete, duplicated, or outside the frozen sample")
    dev_rows = read_jsonl(DEV_SIGNALS)
    if len(dev_rows) != 150 or any(row.get("provider_errors") for row in dev_rows):
        raise SystemExit("Frozen development comparison is incomplete")

    x = matrix(rows)
    gold = np.asarray([row["gold_label"] for row in rows])
    folds = folds_for(rows)
    matrix_bytes = json.dumps(
        {
            "schema": FEATURE_SCHEMA_VERSION,
            "ids": [row["example_id"] for row in rows],
            "labels": gold.tolist(),
            "values": x.tolist(),
        },
        separators=(",", ":"),
    ).encode()
    feature_hash = hashlib.sha256(matrix_bytes).hexdigest()
    signal_file_hash = hashlib.sha256(SIGNALS.read_bytes()).hexdigest()

    direct = select_direct(x, gold, folds)
    staged = select_two_stage(x, gold, folds)
    direct_cv = fold_report(
        gold, model_a_predictions(direct["predicted"], direct["probability"], CONTRADICTION_THRESHOLD), folds
    )
    raw_direct_cv = fold_report(gold, direct["predicted"], folds)
    staged_cv = fold_report(gold, staged["predicted"], folds)
    tradeoff = threshold_tradeoff(gold, direct)
    calibration_result = calibration(x, gold, folds, direct)

    ablations = {}
    for name, feature_names in ABLATIONS.items():
        selected = select_direct(matrix(rows, feature_names), gold, folds)
        ablations[name] = {
            "features": list(feature_names),
            "selection": compact_selection(selected),
            "cross_validation": fold_report(gold, selected["predicted"], folds),
        }

    classifier = logistic(direct["C"], direct["class_weight"]).fit(x, gold)
    model = ConservativeModelA(classifier, CONTRADICTION_THRESHOLD)
    staged_model = TwoStageVerifier.fit(
        x,
        gold,
        staged["C"],
        staged["class_weight"],
        staged["support_threshold"],
        staged["contradiction_threshold"],
    )
    metadata = {
        "classifier_version": "scifact-model-a-final-v1",
        "model_type": "multiclass logistic regression with contradiction abstention",
        "scikit_learn_version": sklearn.__version__,
        "python_version": platform.python_version(),
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "feature_order": list(FEATURE_NAMES),
        "class_mapping": list(LABELS),
        "estimator_class_order": classifier.classes_.tolist(),
        "training_data_identifier": "SciFact release/latest claims_train.jsonl (809/809)",
        "training_feature_matrix_sha256": feature_hash,
        "training_signals_file_sha256": signal_file_hash,
        "training_date": date.today().isoformat(),
        "contradiction_threshold": CONTRADICTION_THRESHOLD,
        "abstention_label": "INSUFFICIENT_EVIDENCE",
        "score_is_calibrated": False,
        "integration_status": "frozen for future shadow mode; production still uses rules",
        "trust_scope": "Internal project artifact; do not load user-provided joblib files.",
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    artifact_path = OUTPUT / "model_a_frozen.joblib"
    artifact_size = save_model(artifact_path, model, metadata)
    started = perf_counter()
    loaded, loaded_metadata = load_model(artifact_path)
    load_ms = (perf_counter() - started) * 1000
    if loaded_metadata != metadata:
        raise ValueError("Frozen model metadata changed during serialization")

    # The operating point was fixed using training folds before this dev comparison.
    dev_x = matrix(dev_rows)
    dev_gold = np.asarray([row["gold_label"] for row in dev_rows])
    dev_a_raw = classifier.predict(dev_x)
    dev_a = loaded.predict(dev_x)
    dev_b = staged_model.predict(dev_x)
    prior = json.loads((PREVIOUS_OUTPUT / "summary.json").read_text(encoding="utf-8"))
    baseline = json.loads(BASELINE_SUMMARY.read_text(encoding="utf-8"))
    predictions = [
        {
            "example_id": row["example_id"],
            "claim": row["claim"],
            "gold_label": row["gold_label"],
            "rule_prediction": row["predicted_label"],
            "previous_model_a_prediction": prior_row["model_a_prediction"],
            "final_model_a_raw_prediction": str(raw_a),
            "final_model_a_prediction": str(a),
            "final_model_b_prediction": str(b),
        }
        for row, prior_row, raw_a, a, b in zip(
            dev_rows,
            read_jsonl(PREVIOUS_OUTPUT / "dev_predictions.jsonl"),
            dev_a_raw,
            dev_a,
            dev_b,
            strict=True,
        )
    ]
    if any(
        row["example_id"] != old["example_id"]
        for row, old in zip(dev_rows, read_jsonl(PREVIOUS_OUTPUT / "dev_predictions.jsonl"), strict=True)
    ):
        raise ValueError("Previous and final dev samples differ")
    errors = [row for row in predictions if row["final_model_a_prediction"] != row["gold_label"]]
    for path, items in (
        (OUTPUT / "dev_predictions.jsonl", predictions),
        (OUTPUT / "dev_errors.jsonl", errors),
    ):
        path.write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in items), encoding="utf-8"
        )

    importance = {
        "standardized_coefficients": coefficients(classifier, FEATURE_NAMES, len(FEATURE_NAMES)),
        "interpretation": "Associations in standardized training features, not causal importance.",
    }
    accounting = json.loads(
        (OUTPUT / "train_signals" / "request_accounting.json").read_text(encoding="utf-8")
    )
    footprint = {
        "artifact_bytes": artifact_size,
        "load_milliseconds": load_ms,
        "prediction_milliseconds_per_example": timed_predict(loaded, dev_x),
        "memory_probe": measure_loaded_memory(artifact_path),
    }
    summary = {
        "scope": "SciFact claim verification; frozen research candidate for future shadow mode",
        "training": {
            "completed": len(rows),
            "requested": 809,
            "feature_schema_version": FEATURE_SCHEMA_VERSION,
            "feature_matrix_sha256": feature_hash,
            "signals_file_sha256": signal_file_hash,
            "fold_strategy": "five official SciFact development fold assignments restricted to train IDs",
            "seed": 42,
        },
        "provider_accounting": accounting,
        "model_a": {
            "selection": compact_selection(direct),
            "raw_cross_validation": raw_direct_cv,
            "selected_cross_validation": direct_cv,
            "selected_fold_mean_std": complete_fold_stats(direct_cv),
        },
        "model_b": {
            "selection": compact_selection(staged),
            "cross_validation": staged_cv,
            "fold_mean_std": complete_fold_stats(staged_cv),
        },
        "selected_operating_point": {
            "model": "A",
            "contradiction_threshold": CONTRADICTION_THRESHOLD,
            "abstention": "CONTRADICTED below threshold becomes INSUFFICIENT_EVIDENCE",
            "selection_basis": "training-fold contradiction safety/recall trade-off, fixed before dev inspection",
        },
        "calibration": calibration_result,
        "dev_comparison": {
            "disclosure": "Previously inspected 150-example development comparison, not an unbiased final test.",
            "rules": baseline["classification"],
            "previous_incomplete_model_a": prior["dev_comparison"]["model_a"],
            "final_model_a_raw": rows_metrics(dev_gold, dev_a_raw),
            "final_model_a": rows_metrics(dev_gold, dev_a),
            "final_model_b": rows_metrics(dev_gold, dev_b),
        },
        "artifact": footprint,
        "production_behavior_changed": False,
        "score_is_calibrated": False,
    }
    write_json(OUTPUT / "summary.json", summary)
    write_json(
        OUTPUT / "fold_metrics.json",
        {"model_a_raw": raw_direct_cv, "model_a_selected": direct_cv, "model_b": staged_cv},
    )
    write_json(OUTPUT / "threshold_tradeoff.json", tradeoff)
    write_json(OUTPUT / "ablation_results.json", ablations)
    write_json(OUTPUT / "feature_importance.json", importance)
    write_json(OUTPUT / "model_metadata.json", metadata)
    (OUTPUT / "final_report.md").write_text(
        report(summary, tradeoff, ablations, importance), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "training_completed": len(rows),
                "selected_threshold": CONTRADICTION_THRESHOLD,
                "model_a_cv": direct_cv["pooled"],
                "model_b_cv": staged_cv["pooled"],
                "dev": summary["dev_comparison"],
                "artifact": footprint,
            },
            indent=2,
        )
    )


def report(
    summary: dict[str, Any],
    tradeoff: list[dict[str, Any]],
    ablations: dict[str, Any],
    importance: dict[str, Any],
) -> str:
    a = summary["model_a"]["selected_cross_validation"]
    b = summary["model_b"]["cross_validation"]
    dev = summary["dev_comparison"]
    lines = [
        "# Frozen SciFact learned-verifier candidate",
        "",
        "This measures claim-verification performance on SciFact. The completed feature matrix has 809/809 clean records. Model development used the five official training folds. The previously inspected 150-example dev sample is a development comparison, not an unbiased final test. Production rules remain active; the candidate is frozen for later shadow-mode integration.",
        "",
        f"Feature matrix SHA-256: `{summary['training']['feature_matrix_sha256']}`. Signal file SHA-256: `{summary['training']['signals_file_sha256']}`.",
        "",
        "## Training-fold comparison",
        "",
        "| Model | Accuracy | Macro precision | Macro recall | Macro F1 | Contradiction precision | Contradiction recall | False contradiction | False support | No-info recall |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, result in (("A selected 0.70", a["pooled"]), ("B selected", b["pooled"])):
        lines.append(
            f"| {name} | {result['accuracy']:.4f} | {result['macro_precision']:.4f} | {result['macro_recall']:.4f} | {result['macro_f1']:.4f} | {result['per_class']['CONTRADICTED']['precision']:.4f} | {result['contradiction_recall']:.4f} | {result['false_contradiction_rate']:.4f} | {result['false_support_rate']:.4f} | {result['per_class']['INSUFFICIENT_EVIDENCE']['recall']:.4f} |"
        )
    lines += [
        "",
        "Fold-level confusion matrices and mean/standard deviation of every major metric are in `fold_metrics.json` and `summary.json`. Hyperparameters were selected with the prior frozen search space and macro-F1 selection rule. The additional Model A threshold was selected from training-fold predictions only; these selection and evaluation folds overlap, so their estimates may be optimistic.",
        "",
        "## Model A contradiction operating points",
        "",
        "| Threshold | Contradiction precision | Recall | False contradiction | Macro F1 | No-info prediction rate |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for row in tradeoff:
        lines.append(
            f"| {row['contradiction_threshold']:.2f}{' selected' if row['selected'] else ''} | {row['contradiction_precision']:.4f} | {row['contradiction_recall']:.4f} | {row['false_contradiction_rate']:.4f} | {row['macro_f1']:.4f} | {row['insufficient_evidence_rate']:.4f} |"
        )
    lines += [
        "",
        "The 0.70 point trades contradiction recall for fewer false contradiction decisions. It abstains to INSUFFICIENT_EVIDENCE when a raw Model A contradiction has lower confidence. Scores remain uncalibrated.",
        "",
        f"Calibration experiment: `{json.dumps(summary['calibration'])}`. No calibration was applied to the frozen artifact.",
        "",
        "## Feature ablations",
        "",
        "| Feature set | Macro F1 | Contradiction recall | False contradiction |",
        "|---|---:|---:|---:|",
    ]
    for name, values in ablations.items():
        result = values["cross_validation"]["pooled"]
        lines.append(
            f"| {name} | {result['macro_f1']:.4f} | {result['contradiction_recall']:.4f} | {result['false_contradiction_rate']:.4f} |"
        )
    leading = {label: values[:5] for label, values in importance["standardized_coefficients"].items()}
    lines += [
        "",
        "Ablations use each feature set's frozen hyperparameter search and raw argmax predictions; they do not inherit the selected Model A contradiction threshold. Coefficients in `feature_importance.json` are associations, not causes. Claim/evidence length and numeric-count coefficients should be treated as possible SciFact shortcuts if large.",
        f"Leading standardized coefficients by class: `{json.dumps(leading)}`. Claim length terms are among the largest for contradiction and no-info, so dataset shortcut learning remains a concern.",
        "",
        "## Previously inspected dev comparison",
        "",
        "| System | Accuracy | Macro F1 | Contradiction precision | Recall | False contradiction | False support |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name in (
        "rules",
        "previous_incomplete_model_a",
        "final_model_a_raw",
        "final_model_a",
        "final_model_b",
    ):
        result = dev[name]
        lines.append(
            f"| {name} | {result['accuracy']:.4f} | {result['macro_f1']:.4f} | {result['per_class']['CONTRADICTED']['precision']:.4f} | {result['contradiction_recall']:.4f} | {result['false_contradiction_rate']:.4f} | {result['false_support_rate']:.4f} |"
        )
    artifact = summary["artifact"]
    accounting = summary["provider_accounting"]
    lines += [
        "",
        "The raw completed-data Model A row is descriptive only. The frozen candidate is the 0.70 abstention row; the difference isolates the safety threshold's cost on this already inspected sample. No threshold was changed after viewing dev results.",
        "",
        "## Transport, footprint, and limits",
        "",
        f"New collection: `{accounting['current_run']}`; quota events: `{accounting['quota_events']}`. Historical request totals were not reconstructed.",
        f"Artifact: {artifact['artifact_bytes']} bytes; load {artifact['load_milliseconds']:.3f} ms; prediction {artifact['prediction_milliseconds_per_example']:.4f} ms/example; memory probe: `{artifact['memory_probe']}`.",
        "",
        "This result does not establish cross-domain generalization or hallucination-detection accuracy. The next step is end-to-end shadow comparison against the unchanged rule verifier, followed by a separate cross-domain FEVER study.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
