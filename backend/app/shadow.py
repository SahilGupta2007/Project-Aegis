"""Observational Model A adapter. It has no production decision authority."""

from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from app.config import Settings
from app.schemas import ClaimStatus, Evidence, ShadowDiagnostic, VerificationMode

# Only the internally frozen bytes may be deserialized, even when a path is configured.
TRUSTED_ARTIFACT_SHA256 = "78fae3b363e1aa925ab7dbcdeb4b0a7870416f416c8b7d34ff8cd2a759fb58f1"
FEATURE_ORDER_SHA256 = "6c062841b465d1fa3ac72f266e40d6c6023ac933013c1d19da7a0164bbcf75f0"
TRAINING_MATRIX_SHA256 = "d3b5b42a10f3adae0912a10d99dd794adb4da34be446c06c543dc37cd18eb2f8"
CLASSES = ("SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE")
THRESHOLD = 0.70


class ShadowVerifier:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.enabled = settings.aegis_learned_verifier_mode == "shadow"
        self.model: Any = None
        self.metadata: dict[str, Any] = {}
        self.status = "disabled" if not self.enabled else "degraded"
        self.error_code: str | None = None
        self.artifact_bytes = 0
        self.load_latency_ms = 0.0
        if self.enabled:
            started = perf_counter()
            self._load()
            self.load_latency_ms = (perf_counter() - started) * 1000

    def _load(self) -> None:
        path = Path(self.settings.aegis_learned_model_path)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[1] / path
        try:
            content = path.read_bytes()
            self.artifact_bytes = len(content)
            if hashlib.sha256(content).hexdigest() != TRUSTED_ARTIFACT_SHA256:
                self.error_code = "untrusted_artifact_hash"
                return
            # Optional dependencies are imported only after trust validation and only in shadow mode.
            import sklearn
            from sklearn.linear_model import LogisticRegression

            from benchmarks.learned import FEATURE_NAMES, ConservativeModelA, extract_features, load_model

            model, metadata = load_model(BytesIO(content))
            order_hash = hashlib.sha256(
                json.dumps(metadata["feature_order"], separators=(",", ":")).encode()
            ).hexdigest()
            if (
                not isinstance(model, ConservativeModelA)
                or not isinstance(model.classifier.named_steps["model"], LogisticRegression)
                or metadata.get("model_type")
                != "multiclass logistic regression with contradiction abstention"
                or metadata.get("classifier_version") != "scifact-model-a-final-v1"
                or metadata.get("feature_schema_version") != "scifact-aggregate-v1"
                or metadata.get("feature_order") != list(FEATURE_NAMES)
                or order_hash != FEATURE_ORDER_SHA256
                or metadata.get("class_mapping") != list(CLASSES)
                or metadata.get("estimator_class_order") != model.classifier.classes_.tolist()
                or set(model.classifier.classes_) != set(CLASSES)
                or metadata.get("training_feature_matrix_sha256") != TRAINING_MATRIX_SHA256
                or metadata.get("contradiction_threshold") != THRESHOLD
                or model.contradiction_threshold != THRESHOLD
                or metadata.get("score_is_calibrated") is not False
                or metadata.get("scikit_learn_version") != sklearn.__version__
            ):
                self.error_code = "incompatible_model_metadata"
                return
            self.model, self.metadata = model, metadata
            self.feature_names, self.extract_features = FEATURE_NAMES, extract_features
            self.status = "ready"
        except FileNotFoundError:
            self.error_code = "artifact_missing"
        except ImportError:
            self.error_code = "optional_dependency_unavailable"
        except Exception:
            self.error_code = "artifact_invalid"

    def observe(
        self, text: str, rule_status: ClaimStatus, evidence: list[Evidence], mode: VerificationMode
    ) -> ShadowDiagnostic | None:
        if not self.enabled:
            return None
        started = perf_counter()
        diagnostic = ShadowDiagnostic(
            rule_status=rule_status,
            model_version=self.metadata.get("classifier_version"),
            feature_schema_version=self.metadata.get("feature_schema_version"),
            feature_order_sha256=FEATURE_ORDER_SHA256 if self.model is not None else None,
        )
        try:
            if self.model is None:
                diagnostic.error_code = self.error_code
            elif self.settings.aegis_embedding_provider != "huggingface":
                diagnostic.error_code = "incompatible_embedding_provider"
            elif (
                mode != "binary_entailment"
                or self.settings.hf_embedding_model != "BAAI/bge-small-en-v1.5"
                or self.settings.hf_nli_model != "facebook/bart-large-mnli"
                or self.settings.hf_embedding_dimension != 384
                or self.settings.hf_embedding_url
                or self.settings.hf_nli_url
            ):
                diagnostic.error_code = "incompatible_remote_signals"
            elif not evidence:
                diagnostic.error_code = "evidence_unavailable"
            elif any(
                not item.independent
                or item.evidence_support_score is None
                or item.ranking_method != "embedding"
                or item.verifier_error
                for item in evidence
            ):
                diagnostic.error_code = "incomplete_or_incompatible_features"
            else:
                phase = perf_counter()
                # The frozen feature function consumes copies of existing signals; no remote calls.
                features = self.extract_features(
                    {
                        "claim": text,
                        "selected_evidence": [item.model_dump(mode="json") for item in evidence],
                        "deterministic_conflict": any(item.deterministic_conflict for item in evidence),
                    }
                )
                x = np.asarray([[features[name] for name in self.feature_names]], dtype=float)
                diagnostic.feature_latency_ms = (perf_counter() - phase) * 1000
                phase = perf_counter()
                raw = str(self.model.classifier.predict(x)[0])
                probability = self.model.predict_proba(x)[0]
                classes = list(self.model.classifier.classes_)
                score = float(probability[classes.index("CONTRADICTED")])
                predicted = str(self.model.predict(x)[0])
                if (
                    raw not in CLASSES
                    or predicted not in CLASSES
                    or not np.isfinite(score)
                    or not 0 <= score <= 1
                ):
                    raise ValueError("Invalid shadow prediction")
                diagnostic.inference_latency_ms = (perf_counter() - phase) * 1000
                diagnostic.status = predicted
                diagnostic.raw_class = raw
                diagnostic.contradiction_score = score
                diagnostic.abstained = raw == "CONTRADICTED" and predicted == "INSUFFICIENT_EVIDENCE"
                diagnostic.model_status = "ready"
                diagnostic.agree = rule_status == predicted
                diagnostic.disagreement_type = (
                    f"AGREE_{predicted}" if diagnostic.agree else f"RULE_{rule_status}_SHADOW_{predicted}"
                )
                diagnostic.reason = (
                    "Shadow classifier abstained to INSUFFICIENT_EVIDENCE."
                    if diagnostic.abstained
                    else "Shadow classifier predicted CONTRADICTED above the frozen contradiction threshold."
                    if predicted == "CONTRADICTED"
                    else f"Shadow classifier predicted {predicted}."
                )
            if diagnostic.error_code:
                diagnostic.reason = f"Shadow prediction unavailable: {diagnostic.error_code}."
        except Exception:
            # A learned-model failure is isolated from all authoritative rule fields.
            diagnostic = ShadowDiagnostic(
                rule_status=rule_status,
                error_code="shadow_inference_failed",
                reason="Shadow inference failed; production rules remain authoritative.",
            )
        diagnostic.total_latency_ms = (perf_counter() - started) * 1000
        return diagnostic
