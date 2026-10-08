import numpy as np

from benchmarks.learned import (
    FEATURE_NAMES,
    FEATURE_SCHEMA_VERSION,
    LABELS,
    ConservativeModelA,
    TwoStageVerifier,
    extract_features,
    load_model,
    load_model_or_fallback,
    logistic,
    matrix,
    save_model,
)
from scripts.run_learned_verifier import direct_oof, rows_metrics


def signal_row(label="SUPPORTED", support=0.9, embedding=0.8, claim="Drug reduces risk by 20%."):
    return {
        "claim": claim,
        "gold_label": label,
        "deterministic_conflict": label == "CONTRADICTED",
        "selected_evidence": [
            {
                "snippet": "The drug reduces risk by 20 percent.",
                "url": "https://example.test/paper",
                "retrieval_score": embedding,
                "evidence_support_score": support,
                "deterministic_conflict": label == "CONTRADICTED",
                "mismatches": {"numeric_mismatch": label == "CONTRADICTED"},
            }
        ],
    }


def training_rows():
    rows = []
    for index in range(10):
        rows.extend(
            [
                signal_row("SUPPORTED", 0.95 - index / 100, 0.9),
                signal_row("CONTRADICTED", 0.05 + index / 100, 0.85, "Drug increases risk by 40%."),
                signal_row("INSUFFICIENT_EVIDENCE", 0.4 + index / 100, 0.4, "Drug affects risk."),
            ]
        )
    return rows


def test_feature_extraction_order_missing_and_nonfinite():
    values = extract_features({"claim": "", "selected_evidence": []})
    assert tuple(values) == FEATURE_NAMES
    assert matrix([{"claim": ""}]).shape == (1, len(FEATURE_NAMES))
    row = signal_row()
    row["selected_evidence"][0]["retrieval_score"] = None
    row["selected_evidence"][0]["evidence_support_score"] = float("inf")
    assert np.isfinite(matrix([row])).all()
    assert values["support_max"] == 0


def test_train_predict_class_mapping_and_two_stage_abstention():
    rows = training_rows()
    x = matrix(rows)
    y = np.asarray([row["gold_label"] for row in rows])
    direct = logistic().fit(x, y)
    assert set(direct.predict(x)) == set(LABELS)
    staged = TwoStageVerifier.fit(x, y)
    assert set(staged.predict(x)) == set(LABELS)
    staged.support_threshold = 1.1
    staged.contradiction_threshold = 1.1
    assert set(staged.predict(x)) == {"INSUFFICIENT_EVIDENCE"}


def test_serialization_and_missing_or_corrupt_fallback(tmp_path):
    rows = training_rows()
    model = logistic().fit(matrix(rows), np.asarray([row["gold_label"] for row in rows]))
    path = tmp_path / "model.joblib"
    metadata = {
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "feature_order": list(FEATURE_NAMES),
        "class_mapping": list(LABELS),
        "score_is_calibrated": False,
    }
    assert save_model(path, model, metadata) > 0
    loaded, loaded_metadata = load_model(path)
    assert loaded_metadata["class_mapping"] == list(LABELS)
    assert loaded.predict(matrix(rows[:1]))[0] == model.predict(matrix(rows[:1]))[0]
    assert loaded_metadata["score_is_calibrated"] is False
    metadata["feature_order"] = list(reversed(FEATURE_NAMES))
    save_model(path, model, metadata)
    missing_schema, status = load_model_or_fallback(path)
    assert missing_schema is None and status["degraded"]
    metadata["feature_order"] = list(FEATURE_NAMES)
    metadata["feature_schema_version"] = "unsupported"
    save_model(path, model, metadata)
    unsupported, status = load_model_or_fallback(path)
    assert unsupported is None and status["degraded"]
    metadata["feature_schema_version"] = FEATURE_SCHEMA_VERSION
    metadata["class_mapping"] = ["SUPPORTED"]
    save_model(path, model, metadata)
    wrong_classes, status = load_model_or_fallback(path)
    assert wrong_classes is None and status["degraded"]
    missing, status = load_model_or_fallback(tmp_path / "missing.joblib")
    assert missing is None and status["verification_mode"] == "rules" and status["degraded"]
    path.write_bytes(b"not a joblib artifact")
    corrupt, status = load_model_or_fallback(path)
    assert corrupt is None and status["degraded"]


def test_conservative_model_a_abstains_only_on_weak_contradictions():
    rows = training_rows()
    x = matrix(rows)
    gold = np.asarray([row["gold_label"] for row in rows])
    classifier = logistic().fit(x, gold)
    direct = classifier.predict(x)
    abstaining = ConservativeModelA(classifier, 1.0).predict(x)
    assert "CONTRADICTED" in direct
    assert "CONTRADICTED" not in abstaining
    assert np.all(abstaining[direct != "CONTRADICTED"] == direct[direct != "CONTRADICTED"])


def test_metrics_and_cross_validation_are_deterministic():
    rows = training_rows()
    x = matrix(rows)
    y = np.asarray([row["gold_label"] for row in rows])
    folds = np.asarray([(index % 5) + 1 for index in range(len(rows))])
    first, _ = direct_oof(x, y, folds, 1.0, "balanced")
    second, _ = direct_oof(x, y, folds, 1.0, "balanced")
    assert first.tolist() == second.tolist()
    metrics = rows_metrics(y, first)
    assert 0 <= metrics["false_contradiction_rate"] <= 1
    assert set(metrics["confusion_matrix"]) == set(LABELS)
