from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any, Iterable

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.text import overlap, tokens

LABELS = ("SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE")
FEATURE_SCHEMA_VERSION = "scifact-aggregate-v1"

FEATURES: dict[str, str] = {
    "support_max": "Maximum BART evidence-support score.",
    "support_mean": "Mean BART evidence-support score.",
    "support_min": "Minimum BART evidence-support score.",
    "support_median": "Median BART evidence-support score.",
    "support_std": "Population standard deviation of BART support scores.",
    "support_second": "Second-highest BART support score, or zero.",
    "support_top_gap": "Highest minus second-highest BART support score.",
    "embedding_max": "Maximum claim/evidence embedding cosine similarity.",
    "embedding_mean": "Mean claim/evidence embedding cosine similarity.",
    "embedding_min": "Minimum claim/evidence embedding cosine similarity.",
    "embedding_std": "Population standard deviation of embedding similarities.",
    "lexical_max": "Maximum deterministic claim-token coverage by evidence.",
    "lexical_mean": "Mean deterministic claim-token coverage by evidence.",
    "lexical_min": "Minimum deterministic claim-token coverage by evidence.",
    "lexical_std": "Population standard deviation of lexical coverage.",
    "support_x_embedding": "Product of maximum support and embedding scores.",
    "support_x_lexical": "Product of maximum support and lexical scores.",
    "embedding_x_lexical": "Product of maximum embedding and lexical scores.",
    "passage_count": "Number of selected evidence passages.",
    "relevant_passage_count": "Passages meeting production embedding relevance 0.55.",
    "high_support_passage_count": "Passages with support score at least 0.8.",
    "document_count": "Distinct selected evidence document URLs/titles.",
    "supporting_document_count": "Distinct documents with a high-support passage.",
    "conflicting_document_count": "Distinct documents with a strict deterministic conflict.",
    "numeric_mismatch": "Any deterministic numeric mismatch.",
    "year_or_date_mismatch": "Any deterministic year or date mismatch.",
    "percentage_mismatch": "Any deterministic percentage mismatch.",
    "currency_mismatch": "Any deterministic currency mismatch.",
    "unit_mismatch": "Any deterministic unit mismatch.",
    "negation_mismatch": "Any deterministic negation mismatch.",
    "strict_contradiction": "Any strict deterministic contradiction flag.",
    "claim_token_count": "Number of normalized claim tokens.",
    "claim_character_count": "Claim character length.",
    "evidence_token_count": "Total normalized tokens in selected evidence.",
    "evidence_character_count": "Total selected-evidence character length.",
    "claim_numeric_count": "Number of numeric values in the claim.",
    "evidence_numeric_count": "Number of numeric values in selected evidence.",
}
FEATURE_NAMES = tuple(FEATURES)

BART_ONLY = (
    "support_max",
    "support_mean",
    "support_min",
    "support_median",
    "support_std",
    "support_second",
    "support_top_gap",
    "passage_count",
    "high_support_passage_count",
)
BART_EMBEDDING = BART_ONLY + (
    "embedding_max",
    "embedding_mean",
    "embedding_min",
    "embedding_std",
    "support_x_embedding",
    "relevant_passage_count",
)
BART_LEXICAL = BART_ONLY + (
    "lexical_max",
    "lexical_mean",
    "lexical_min",
    "lexical_std",
    "support_x_lexical",
)
BART_EMBEDDING_LEXICAL = (
    BART_EMBEDDING
    + tuple(name for name in BART_LEXICAL if name not in BART_EMBEDDING)
    + ("embedding_x_lexical",)
)
MISMATCH_FEATURES = {
    "numeric_mismatch",
    "year_or_date_mismatch",
    "percentage_mismatch",
    "currency_mismatch",
    "unit_mismatch",
    "negation_mismatch",
    "strict_contradiction",
}
ABLATIONS = {
    "bart_only": BART_ONLY,
    "bart_plus_embedding": BART_EMBEDDING,
    "bart_plus_lexical": BART_LEXICAL,
    "bart_plus_embedding_plus_lexical": BART_EMBEDDING_LEXICAL,
    "all_aggregate": FEATURE_NAMES,
    "all_minus_mismatch_flags": tuple(name for name in FEATURE_NAMES if name not in MISMATCH_FEATURES),
}


def _stats(values: list[float]) -> tuple[float, float, float, float, float]:
    clean = [value for value in values if math.isfinite(value)]
    if not clean:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    return max(clean), float(np.mean(clean)), min(clean), float(np.median(clean)), float(np.std(clean))


def _safe_float(value: Any) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else 0.0
    except (TypeError, ValueError):
        return 0.0


def _number_count(text: str) -> int:
    return len(re.findall(r"(?<!\w)[+-]?(?:\d+(?:[.,]\d+)*)", text))


def extract_features(row: dict[str, Any]) -> dict[str, float]:
    """Extract label-free aggregate production signals in a fixed order."""
    claim = str(row.get("claim", ""))
    evidence = row.get("selected_evidence") or []
    support = [
        _safe_float(item["evidence_support_score"])
        for item in evidence
        if item.get("evidence_support_score") is not None
    ]
    embeddings = [_safe_float(item.get("retrieval_score")) for item in evidence]
    lexical = [overlap(claim, str(item.get("snippet", ""))) for item in evidence]
    support_max, support_mean, support_min, support_median, support_std = _stats(support)
    embedding_max, embedding_mean, embedding_min, _, embedding_std = _stats(embeddings)
    lexical_max, lexical_mean, lexical_min, _, lexical_std = _stats(lexical)
    ranked_support = sorted((value for value in support if math.isfinite(value)), reverse=True)
    support_second = ranked_support[1] if len(ranked_support) > 1 else 0.0
    mismatches = {
        name for item in evidence for name, value in (item.get("mismatches") or {}).items() if value
    }
    documents = {str(item.get("url") or item.get("title") or "") for item in evidence}
    high_support_documents = {
        str(item.get("url") or item.get("title") or "")
        for item in evidence
        if float(item.get("evidence_support_score") or 0.0) >= 0.8
    }
    conflict_documents = {
        str(item.get("url") or item.get("title") or "")
        for item in evidence
        if item.get("deterministic_conflict")
    }
    snippets = [str(item.get("snippet", "")) for item in evidence]
    values = {
        "support_max": support_max,
        "support_mean": support_mean,
        "support_min": support_min,
        "support_median": support_median,
        "support_std": support_std,
        "support_second": support_second,
        "support_top_gap": support_max - support_second,
        "embedding_max": embedding_max,
        "embedding_mean": embedding_mean,
        "embedding_min": embedding_min,
        "embedding_std": embedding_std,
        "lexical_max": lexical_max,
        "lexical_mean": lexical_mean,
        "lexical_min": lexical_min,
        "lexical_std": lexical_std,
        "support_x_embedding": support_max * embedding_max,
        "support_x_lexical": support_max * lexical_max,
        "embedding_x_lexical": embedding_max * lexical_max,
        "passage_count": len(evidence),
        "relevant_passage_count": sum(value >= 0.55 for value in embeddings),
        "high_support_passage_count": sum(value >= 0.8 for value in support),
        "document_count": len(documents - {""}),
        "supporting_document_count": len(high_support_documents - {""}),
        "conflicting_document_count": len(conflict_documents - {""}),
        "numeric_mismatch": "numeric_mismatch" in mismatches,
        "year_or_date_mismatch": bool({"year_mismatch", "date_mismatch"} & mismatches),
        "percentage_mismatch": "percentage_mismatch" in mismatches,
        "currency_mismatch": "currency_mismatch" in mismatches,
        "unit_mismatch": "unit_mismatch" in mismatches,
        "negation_mismatch": "negation_mismatch" in mismatches,
        "strict_contradiction": bool(row.get("deterministic_conflict")),
        "claim_token_count": len(tokens(claim)),
        "claim_character_count": len(claim),
        "evidence_token_count": sum(len(tokens(text)) for text in snippets),
        "evidence_character_count": sum(map(len, snippets)),
        "claim_numeric_count": _number_count(claim),
        "evidence_numeric_count": sum(_number_count(text) for text in snippets),
    }
    return {
        name: float(values[name]) if math.isfinite(float(values[name])) else 0.0 for name in FEATURE_NAMES
    }


def matrix(rows: Iterable[dict[str, Any]], names: tuple[str, ...] = FEATURE_NAMES) -> np.ndarray:
    return np.asarray([[extract_features(row).get(name, 0.0) for name in names] for row in rows], dtype=float)


def logistic(c: float = 1.0, class_weight: str | None = None) -> Pipeline:
    return Pipeline(
        [
            ("scale", StandardScaler()),
            (
                "model",
                LogisticRegression(C=c, class_weight=class_weight, max_iter=2000, random_state=42),
            ),
        ]
    )


@dataclass
class TwoStageVerifier:
    support_model: Pipeline
    contradiction_model: Pipeline
    support_threshold: float = 0.5
    contradiction_threshold: float = 0.5

    @classmethod
    def fit(
        cls,
        x: np.ndarray,
        y: np.ndarray,
        c: float = 1.0,
        class_weight: str | None = None,
        support_threshold: float = 0.5,
        contradiction_threshold: float = 0.5,
    ) -> TwoStageVerifier:
        support = logistic(c, class_weight).fit(x, y == "SUPPORTED")
        non_support = y != "SUPPORTED"
        contradiction = logistic(c, class_weight).fit(x[non_support], y[non_support] == "CONTRADICTED")
        return cls(support, contradiction, support_threshold, contradiction_threshold)

    @staticmethod
    def _positive_probability(model: Pipeline, x: np.ndarray) -> np.ndarray:
        classes = list(model.classes_)
        return model.predict_proba(x)[:, classes.index(True)]

    def predict_with_scores(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        support = self._positive_probability(self.support_model, x)
        contradiction = self._positive_probability(self.contradiction_model, x)
        predicted = np.full(len(x), "INSUFFICIENT_EVIDENCE", dtype=object)
        predicted[support >= self.support_threshold] = "SUPPORTED"
        predicted[(support < self.support_threshold) & (contradiction >= self.contradiction_threshold)] = (
            "CONTRADICTED"
        )
        return predicted, support, contradiction

    def predict(self, x: np.ndarray) -> np.ndarray:
        return self.predict_with_scores(x)[0]


@dataclass
class ConservativeModelA:
    classifier: Pipeline
    contradiction_threshold: float

    def predict(self, x: np.ndarray) -> np.ndarray:
        predicted = self.classifier.predict(x).astype(object)
        contradiction = self.classifier.predict_proba(x)[
            :, list(self.classifier.classes_).index("CONTRADICTED")
        ]
        predicted[(predicted == "CONTRADICTED") & (contradiction < self.contradiction_threshold)] = (
            "INSUFFICIENT_EVIDENCE"
        )
        return predicted

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        return self.classifier.predict_proba(x)


def save_model(path: Path, model: Any, metadata: dict[str, Any]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "metadata": metadata}, path, compress=3)
    return path.stat().st_size


def load_model(path: Path, expected_schema: str = FEATURE_SCHEMA_VERSION) -> tuple[Any, dict[str, Any]]:
    payload = joblib.load(path)
    if not isinstance(payload, dict) or not isinstance(payload.get("metadata"), dict):
        raise ValueError("Incompatible learned-verifier artifact")
    metadata = payload["metadata"]
    model = payload.get("model")
    if (
        metadata.get("feature_schema_version") != expected_schema
        or metadata.get("feature_order") != list(FEATURE_NAMES)
        or metadata.get("class_mapping") != list(LABELS)
        or model is None
        or not callable(getattr(model, "predict", None))
    ):
        raise ValueError("Incompatible learned-verifier artifact")
    estimator = model.classifier if isinstance(model, ConservativeModelA) else model
    if isinstance(estimator, Pipeline) and (
        estimator.n_features_in_ != len(FEATURE_NAMES) or set(estimator.classes_) != set(LABELS)
    ):
        raise ValueError("Incompatible learned-verifier artifact")
    return model, metadata


def load_model_or_fallback(
    path: Path, expected_schema: str = FEATURE_SCHEMA_VERSION
) -> tuple[Any | None, dict[str, Any]]:
    """Load a trusted internal artifact, or report a conservative rules fallback."""
    try:
        model, metadata = load_model(path, expected_schema)
        return model, {**metadata, "degraded": False}
    except Exception:  # Artifact corruption must never take down the optional verifier.
        return None, {
            "verification_mode": "rules",
            "classifier_version": None,
            "score_is_calibrated": False,
            "feature_schema_version": expected_schema,
            "degraded": True,
        }


def timed_predict(model: Any, x: np.ndarray, repeats: int = 20) -> float:
    started = perf_counter()
    for _ in range(repeats):
        model.predict(x)
    return (perf_counter() - started) * 1000 / (repeats * max(1, len(x)))


def schema_document() -> dict[str, Any]:
    return {
        "version": FEATURE_SCHEMA_VERSION,
        "ordering": list(FEATURE_NAMES),
        "features": FEATURES,
        "missing_value_policy": "Missing, NaN, and infinite numeric signals become 0.0.",
        "excluded": ["example ID", "document ID", "paper identity", "split", "gold rationale index", "label"],
    }


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
