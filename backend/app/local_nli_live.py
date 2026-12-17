"""Development-only live retrieval path; never feeds the production rule verdict."""

from __future__ import annotations

import re
from time import perf_counter
from typing import Literal

import numpy as np
from pydantic import Field

from app.evidence import search_query
from app.experimental_retrieval import ExperimentalWikipediaRetriever, select_evidence
from app.local_nli import MANIFEST
from app.local_nli_experiment import ExperimentalEvidence, ExperimentalNLIRequest, LocalNLIExperiment
from app.providers import ProviderError
from app.schemas import AtomicClaim, StrictModel
from app.text import coverage, looks_factual

# shortcut: lexical qualifiers miss implicit uncertainty; broaden only after labeled live-evidence review.
QUALIFIER = re.compile(
    r"\b(might|could|perhaps|possibly|if|uncertain|inconclusive|allegedly|reportedly|"
    r"proposed|would|planned|future|expected|formerly|until|before|after|roughly|approximately)\b|"
    r"\bas\s+of\b|\bmay\s+(?:have|be|not|still|also)\b|"
    r"\b(?:around|about)\s+(?:[$€£]?\s*[+−-]?\d|\b(?:a\s+)?(?:half|quarter|dozen|hundred|thousand|"
    r"million|billion|trillion|zero|one|two|three|four|five|six|seven|eight|nine|ten)\b|"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?\s+\d)",
    re.I,
)


class ExperimentalInspectionRequest(StrictModel):
    prompt: str = Field(min_length=1, max_length=6000)
    retrieval_strategy: Literal["baseline", "candidate_v1"] | None = None


def milliseconds(start: float) -> float:
    return round((perf_counter() - start) * 1000, 2)


class LocalNLILiveInspection:
    def __init__(self, experiment: LocalNLIExperiment, pipeline):
        self.experiment, self.pipeline = experiment, pipeline

    async def inspect(self, prompt: str, request_id: str, retrieval_strategy: str | None = None) -> dict:
        started = phase = perf_counter()
        # Reuse the frozen production generator/extractor, but never call models.verify (HF BART).
        generation, diagnostics = await self.pipeline.models.generate(prompt)
        generation_ms = milliseconds(phase)
        claims = [claim for claim in generation.claims if claim.verifiable and claim.claim_type == "factual"]
        claims = claims[: self.pipeline.settings.max_claims]
        _, coverage_warning = coverage(generation.answer, [claim.text for claim in claims], prompt)
        extraction_warning = bool(
            coverage_warning
            or diagnostics.grounding_warning
            or diagnostics.extraction_failed
            or diagnostics.limited
            or diagnostics.discarded_claim_count
            or any(looks_factual(c.text) for c in generation.claims if c not in claims)
        )
        failures = [diagnostics.provider_error] if diagnostics.provider_error else []
        return await self.evaluate_claims(
            claims,
            request_id,
            prompt,
            generation.answer,
            diagnostics.extraction_mode,
            diagnostics.retry_count,
            extraction_warning,
            failures,
            generation_ms,
            started,
            retrieval_strategy,
        )

    async def inspect_predefined_claim(
        self, claim: str, request_id: str, retrieval_strategy: str | None = None
    ) -> dict:
        """Use independent live retrieval, without generation or claim extraction."""
        started = perf_counter()
        selected = AtomicClaim(
            text=claim,
            verifiable=True,
            claim_type="factual",
            source_sentence_index=None,
            source_quote=None,
            contextualized=False,
        )
        return await self.evaluate_claims(
            [selected],
            request_id,
            "",
            "",
            "not_used",
            0,
            False,
            [],
            0.0,
            started,
            retrieval_strategy,
        )

    async def evaluate_claims(
        self,
        claims: list[AtomicClaim],
        request_id: str,
        prompt: str,
        answer: str,
        extraction_mode: str,
        retry_count: int,
        extraction_warning: bool,
        failures: list[str],
        generation_ms: float,
        started: float,
        retrieval_strategy: str | None = None,
    ) -> dict:
        strategy = retrieval_strategy or self.pipeline.settings.aegis_experimental_retrieval_strategy
        if strategy not in {"baseline", "candidate_v1"}:
            raise ValueError("Unsupported experimental retrieval strategy")
        phase = perf_counter()
        candidates = []
        retrieval_traces = []
        for claim in claims:
            trace = {"strategy": strategy, "queries": [search_query(claim.text)]}
            try:
                if strategy == "candidate_v1":
                    rows, trace = await ExperimentalWikipediaRetriever(self.pipeline.retriever.http).retrieve(
                        claim.text
                    )
                else:
                    rows = await self.pipeline.retriever.retrieve(claim.text)
                candidates.append(rows)
            except ProviderError as exc:
                failures.append(f"{exc.provider}: {exc.code}")
                candidates.append([])
                trace["error"] = exc.code
            retrieval_traces.append(trace)
        retrieval_ms = milliseconds(phase)
        phase = perf_counter()
        embedding_status = "not_used"
        if any(candidates) and self.pipeline.settings.aegis_embedding_provider != "cloudflare":
            failures.append("cloudflare_embeddings: not_configured")
            embedding_status = "degraded"
        elif any(candidates):
            texts = list(
                dict.fromkeys([c.text for c in claims] + [e.snippet for rows in candidates for e in rows])
            )
            try:
                vectors = np.vstack(
                    [
                        await self.pipeline.models.embed(texts[index : index + 100])
                        for index in range(0, len(texts), 100)
                    ]
                )
                mapped = dict(zip(texts, vectors, strict=True))
                for claim, rows in zip(claims, candidates, strict=True):
                    for evidence in rows:
                        evidence.retrieval_score = float(
                            np.clip(np.dot(mapped[claim.text], mapped[evidence.snippet]), 0, 1)
                        )
                        evidence.ranking_method = "embedding"
                embedding_status = "healthy"
            except ProviderError as exc:
                failures.append(f"{exc.provider}: {exc.code}")
                embedding_status = "degraded"
        embedding_ms = milliseconds(phase)
        outputs = []
        model_was_loaded = self.experiment.model.load_ms > 0
        for claim, rows, trace in zip(claims, candidates, retrieval_traces, strict=True):
            if strategy == "candidate_v1":
                selected, selection = select_evidence(
                    claim.text, rows, self.pipeline.settings.max_evidence_per_claim
                )
            else:
                selected = sorted(rows, key=lambda e: e.retrieval_score, reverse=True)[
                    : self.pipeline.settings.max_evidence_per_claim
                ]
                selection = [
                    {**e.model_dump(), "reason": "embedding_rank", "selected": e in selected} for e in rows
                ]
            trace.update(
                candidate_count=len(rows),
                relevant_count=sum(
                    item["reason"] in {"subject_relation_then_embedding", "lower_rank_within_evidence_budget"}
                    for item in selection
                ),
                candidates=selection,
            )
            if embedding_status != "healthy" or not selected:
                reason = (
                    "no_evidence"
                    if not rows
                    else "embedding_unavailable"
                    if embedding_status != "healthy"
                    else "all_evidence_rejected"
                )
                result = self._abstain(claim, selected, reason)
                result["retrieval_diagnostics"] = trace
                outputs.append(result)
                continue
            request = ExperimentalNLIRequest(
                claim=claim.text,
                evidence=[
                    ExperimentalEvidence(text=e.snippet, source=e.url or e.title, independent=e.independent)
                    for e in selected
                ],
            )
            result = await self.experiment.evaluate(request)
            if result["provider_status"] == "degraded":
                failures.extend(
                    f"local_nli: {row['error']}" for row in result["evidence"] if row.get("error")
                )
            for row, source in zip(result["evidence"], selected, strict=False):
                row.update(
                    title=source.title,
                    url=source.url,
                    retrieval_score=source.retrieval_score,
                    ranking_method=source.ranking_method,
                )
                for field in ("evidence_id", "section", "revision_id", "source_start", "source_end"):
                    if hasattr(source, field):
                        row[field] = getattr(source, field)
            # A separate conservative live-source gate; frozen experimental thresholds remain untouched.
            qualified = bool(QUALIFIER.search(claim.text)) or any(
                QUALIFIER.search(row["snippet"]) for row in result["evidence"]
            )
            if qualified and result["experimental_status"] != "INSUFFICIENT_EVIDENCE":
                result["experimental_status"] = "INSUFFICIENT_EVIDENCE"
                result["review_required"] = True
                result["reason"] = "hedged_or_conditional_source"
            outputs.append(
                {
                    "text": claim.text,
                    "source_sentence_index": claim.source_sentence_index,
                    "source_quote": claim.source_quote,
                    "contextualized": claim.contextualized,
                    "retrieval_diagnostics": trace,
                    **result,
                }
            )
        if extraction_warning:
            for result in outputs:
                result["experimental_status"] = "INSUFFICIENT_EVIDENCE"
                result["review_required"] = True
                result["reason"] = "extraction_uncertain"
        return {
            "scope": "development_only_experiment",
            "production_decision_authority": False,
            "request_id": request_id,
            "prompt": prompt,
            "primary_response": answer,
            "extraction_mode": extraction_mode,
            "extraction_warning": extraction_warning,
            "extraction_retry_count": retry_count,
            "embedding_provider": self.pipeline.settings.aegis_embedding_provider,
            "retrieval_strategy": strategy,
            "embedding_status": embedding_status,
            "model_id": MANIFEST["model_id"],
            "claims": outputs,
            "provider_failures": failures,
            "latency_ms": {
                "generation": generation_ms,
                "wikipedia": retrieval_ms,
                "cloudflare": embedding_ms,
                "tokenization": round(
                    sum(
                        sum(e.get("local_nli", {}).get("tokenization_ms", 0) for e in c.get("evidence", []))
                        for c in outputs
                    ),
                    2,
                ),
                "onnx_inference": round(
                    sum(
                        sum(e.get("local_nli", {}).get("inference_ms", 0) for e in c.get("evidence", []))
                        for c in outputs
                    ),
                    2,
                ),
                "model_loading": 0.0 if model_was_loaded else self.experiment.model.load_ms,
                "total": milliseconds(started),
            },
        }

    @staticmethod
    def _abstain(claim, evidence, reason: str) -> dict:
        return {
            "text": claim.text,
            "source_sentence_index": claim.source_sentence_index,
            "source_quote": claim.source_quote,
            "contextualized": claim.contextualized,
            "experimental_status": "INSUFFICIENT_EVIDENCE",
            "review_required": True,
            "reason": reason,
            "evidence": [
                {
                    "snippet": e.snippet,
                    "title": e.title,
                    "url": e.url,
                    "retrieval_score": e.retrieval_score,
                    "ranking_method": e.ranking_method,
                    "independent": e.independent,
                }
                for e in evidence
            ],
            "provider_status": "not_used",
        }
