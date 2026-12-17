"""Development-only NLI diagnostic, separate from /api/guardrail/inspect and its rule verdicts."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from pydantic import Field

from app.config import Settings
from app.local_nli import DEFAULT_MODEL_PATH, MANIFEST, ROOT, LocalNLI, LocalNLIError
from app.local_nli_policy import EXPERIMENTAL_POLICY, aggregate
from app.schemas import StrictModel


class ExperimentalEvidence(StrictModel):
    text: str = Field(min_length=1, max_length=1200)
    source: str = Field(min_length=1, max_length=300)
    independent: bool = False


class ExperimentalNLIRequest(StrictModel):
    claim: str = Field(min_length=1, max_length=600)
    evidence: list[ExperimentalEvidence] = Field(max_length=3)


class LocalNLIExperiment:
    def __init__(self, settings: Settings):
        self.settings = settings
        path = (
            Path(settings.aegis_local_nli_model_path)
            if settings.aegis_local_nli_model_path
            else DEFAULT_MODEL_PATH
        )
        if not path.is_absolute():
            path = ROOT / path
        self.model = LocalNLI(path, settings.aegis_local_nli_max_length, settings.aegis_local_nli_cpu_threads)
        self.status = "configured_not_tested"

    async def evaluate(self, request: ExperimentalNLIRequest) -> dict:
        started = perf_counter()
        evidence = []
        # One bounded worker, one shared lazy session; no network calls or shadow Model A features.
        for item in request.evidence:
            row = {"snippet": item.text, "source": item.source, "independent": item.independent}
            try:
                row["local_nli"] = (
                    await self.model.predict_async(
                        [(item.text, request.claim)], self.settings.aegis_local_nli_timeout_seconds
                    )
                )[0]
            except LocalNLIError as exc:
                row["error"] = str(exc)
            evidence.append(row)
            if row.get("error"):
                break
        prediction, reason = aggregate(request.claim, evidence, EXPERIMENTAL_POLICY)
        self.status = (
            "degraded" if any(row.get("error") for row in evidence) else "healthy" if evidence else "not_used"
        )
        return {
            "scope": "development_only_experiment",
            "production_decision_authority": False,
            "model_id": MANIFEST["model_id"],
            "model_revision": MANIFEST["revision"],
            "score_is_calibrated": False,
            "experimental_status": prediction,
            "review_required": prediction == "INSUFFICIENT_EVIDENCE",
            "reason": reason,
            "policy": asdict(EXPERIMENTAL_POLICY),
            "provider_status": self.status,
            "evidence": evidence,
            "latency_ms": (perf_counter() - started) * 1000,
        }
