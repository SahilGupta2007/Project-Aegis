import asyncio
import json
import logging
from time import perf_counter

import numpy as np

from app.config import Settings
from app.deterministic import check, strong_conflict
from app.evidence import EvidenceRetriever, context_evidence, diverse_passages
from app.local_nli import MANIFEST, LocalNLIError
from app.local_nli_experiment import LocalNLIExperiment
from app.local_nli_policy import EXPERIMENTAL_POLICY
from app.local_nli_verifier import local_claim_result
from app.providers import ModelProvider, ProviderError
from app.research import RiskModel
from app.schemas import NLI, Evidence, InspectRequest, InspectResponse, ShadowDiagnostic, Summary, Telemetry
from app.shadow import ShadowVerifier
from app.temporal_roles import incumbent_passage, present_role, temporal_mismatch
from app.text import coverage, looks_factual, overlap
from app.verifier import response_verdict, verify_claim

logger = logging.getLogger("aegis")


def elapsed(start: float) -> float:
    return round((perf_counter() - start) * 1000, 2)


class Pipeline:
    def __init__(
        self,
        models: ModelProvider,
        retriever: EvidenceRetriever,
        settings: Settings,
        risk_model: RiskModel | None = None,
        shadow_verifier: ShadowVerifier | None = None,
    ) -> None:
        self.models, self.retriever, self.settings = models, retriever, settings
        self.risk_model = risk_model
        self.shadow_verifier = shadow_verifier if shadow_verifier is not None else ShadowVerifier(settings)
        self.local_nli = (
            LocalNLIExperiment(settings) if settings.aegis_primary_verifier == "local_onnx" else None
        )

    async def inspect(self, request: InspectRequest, request_id: str) -> InspectResponse:
        started = phase = perf_counter()
        local = self.local_nli is not None
        verifier_key = "local_onnx_nli" if local else "huggingface_nli"
        telemetry = Telemetry(
            verification_mode="three_way_nli" if local else self.models.verification_mode,
            verifier_provider="local_onnx" if local else "huggingface",
            verifier_model=MANIFEST["model_id"] if local else self.settings.hf_nli_model,
            embedding_provider=self.settings.aegis_embedding_provider,
            embedding_model=(
                self.settings.cloudflare_embedding_model
                if self.settings.aegis_embedding_provider == "cloudflare"
                else self.settings.hf_embedding_model
            ),
            embedding_pooling=(
                self.settings.cloudflare_embedding_pooling
                if self.settings.aegis_embedding_provider == "cloudflare"
                else None
            ),
            embedding_dimension=(
                384
                if self.settings.aegis_embedding_provider == "cloudflare"
                else self.settings.hf_embedding_dimension
            ),
        )
        embedding_key = f"{self.settings.aegis_embedding_provider}_embeddings"
        telemetry.providers = dict.fromkeys(("groq", "wikipedia", embedding_key, verifier_key), "not_used")
        generation, extraction_diagnostics = await self.models.generate(request.prompt)
        telemetry.generation_latency_ms = elapsed(phase)
        if extraction_diagnostics.provider_error:
            _, code = extraction_diagnostics.provider_error.split(": ", 1)
            telemetry.providers["groq"] = code
            telemetry.provider_failures.append(extraction_diagnostics.provider_error)
        else:
            telemetry.providers["groq"] = "healthy"
        phase = perf_counter()
        extracted = [c for c in generation.claims if c.verifiable and c.claim_type == "factual"]
        claims = extracted[: self.settings.max_claims]
        ratio, warning = coverage(generation.answer, [c.text for c in claims], request.prompt)
        # A generator cannot clear a factual-looking response by marking every claim non-verifiable.
        suspicious_filter = any(looks_factual(c.text) for c in generation.claims if c not in claims)
        telemetry.claim_count = len(generation.claims)
        telemetry.factual_claim_count = len(extracted)
        telemetry.nonverifiable_claim_count = len(generation.claims) - len(extracted)
        telemetry.contextualized_claim_count = sum(c.contextualized for c in generation.claims)
        telemetry.claim_retry_count = extraction_diagnostics.retry_count
        telemetry.claim_grounding_warning = extraction_diagnostics.grounding_warning
        telemetry.discarded_claim_count = extraction_diagnostics.discarded_claim_count
        telemetry.claim_limit_reached = extraction_diagnostics.limited or len(extracted) > len(claims)
        telemetry.claim_coverage_ratio = ratio
        telemetry.claim_coverage_warning = (
            warning
            or suspicious_filter
            or telemetry.claim_limit_reached
            or extraction_diagnostics.grounding_warning
            or extraction_diagnostics.extraction_failed
        )
        telemetry.extraction_mode = extraction_diagnostics.extraction_mode
        telemetry.contextualization_used = bool(telemetry.contextualized_claim_count)
        telemetry.retry_count = telemetry.claim_retry_count
        telemetry.coverage_warning = telemetry.claim_coverage_warning
        telemetry.grounding_warning = telemetry.claim_grounding_warning
        telemetry.extraction_failure = extraction_diagnostics.extraction_failed
        telemetry.coverage_latency_ms = elapsed(phase)

        def failure(exc: ProviderError) -> None:
            telemetry.providers[exc.provider] = exc.code
            message = f"{exc.provider}: {exc.code}"
            if message not in telemetry.provider_failures:
                telemetry.provider_failures.append(message)

        wikipedia_slots = asyncio.Semaphore(2)

        async def retrieve(text: str) -> list[Evidence]:
            found = context_evidence(request.context, text)
            try:
                async with wikipedia_slots:
                    found.extend(await self.retriever.retrieve(text))
                if telemetry.providers["wikipedia"] == "not_used":
                    telemetry.providers["wikipedia"] = "healthy"
            except ProviderError as exc:
                failure(exc)
            unique: dict[str, Evidence] = {}
            for e in found:
                key = e.snippet.casefold()
                if key not in unique or e.independent:
                    unique[key] = e
            role = present_role(text) if local else None
            if role:
                for item in unique.values():
                    if item.independent and item.source_name == "Wikipedia":
                        item.temporal_mismatch = temporal_mismatch(role, item.snippet, item.title)
            ranked = sorted(
                unique.values(),
                key=lambda e: (
                    incumbent_passage(role, e.snippet, e.title),
                    bool(e.temporal_mismatch),
                    e.retrieval_score,
                ),
                reverse=True,
            )
            return diverse_passages(ranked, 6) if local else ranked[:6]

        phase = perf_counter()
        candidates = await asyncio.gather(*(retrieve(c.text) for c in claims))
        telemetry.retrieval_status = telemetry.providers["wikipedia"]
        telemetry.retrieval_latency_ms = elapsed(phase)
        phase = perf_counter()
        if any(candidates):
            # Each distinct text is embedded once per request. No cross-request prompt cache.
            texts = list(
                dict.fromkeys([c.text for c in claims] + [e.snippet for es in candidates for e in es])
            )
            try:
                vectors = await self.models.embed(texts)
                cache = dict(zip(texts, vectors, strict=True))
                for c, es in zip(claims, candidates, strict=True):
                    for e in es:
                        e.retrieval_score = float(np.clip(np.dot(cache[c.text], cache[e.snippet]), 0, 1))
                        e.ranking_method = "embedding"
                telemetry.providers[embedding_key] = "healthy"
                telemetry.embedding_status = "healthy"
                telemetry.retrieval_ranking = "embedding"
            except ProviderError as exc:
                failure(exc)
                telemetry.embedding_status = "degraded"
        telemetry.embedding_latency_ms = elapsed(phase)
        phase = perf_counter()
        if local and telemetry.embedding_status == "degraded":
            telemetry.retrieval_ranking = "lexical_fallback"
            for claim, evidence in zip(claims, candidates, strict=True):
                for item in evidence:
                    item.retrieval_score = overlap(claim.text, item.snippet)
                    item.ranking_method = "lexical"

        def eligible(text: str, item: Evidence) -> bool:
            return item.independent and overlap(text, item.snippet) >= EXPERIMENTAL_POLICY.lexical_relevance

        def select(text: str, evidence: list[Evidence]) -> list[Evidence]:
            limit = self.settings.max_evidence_per_claim
            role = present_role(text) if local else None
            ordered = sorted(
                evidence,
                key=lambda e: (
                    incumbent_passage(role, e.snippet, e.title),
                    local and bool(e.temporal_mismatch),
                    e.retrieval_score,
                ),
                reverse=True,
            )
            if not local:
                return ordered[:limit]
            usable, other = [], []
            for item in ordered:
                (usable if item.temporal_mismatch or eligible(text, item) else other).append(item)
            # Ineligible passages remain visible when there is room, without displacing usable evidence.
            selected = diverse_passages(usable, limit)
            return selected + diverse_passages(other, limit - len(selected))

        ranked = [select(c.text, es) for c, es in zip(claims, candidates, strict=True)]
        telemetry.ranking_latency_ms = elapsed(phase)
        phase = perf_counter()

        async def verify_pair(text: str, evidence: Evidence) -> None:
            try:
                signal = await self.models.verify(evidence.snippet, text)
                evidence.verification_mode = telemetry.verification_mode
                if isinstance(signal, NLI):
                    evidence.nli = signal
                else:
                    evidence.evidence_support_score = signal.evidence_support_score
                if telemetry.providers["huggingface_nli"] == "not_used":
                    telemetry.providers["huggingface_nli"] = "healthy"
            except ProviderError as exc:
                evidence.verification_mode = telemetry.verification_mode
                evidence.verifier_error = exc.code
                failure(exc)

        if self.local_nli is not None:
            # The shared CPU worker is bounded. Batch each claim's eligible passages together.
            for claim, evidence in zip(claims, ranked, strict=True):
                usable = [e for e in evidence if eligible(claim.text, e)]
                if not usable:
                    continue
                try:
                    scores = await self.local_nli.model.predict_async(
                        [(e.snippet, claim.text) for e in usable],
                        self.settings.aegis_local_nli_timeout_seconds,
                    )
                    for e, score in zip(usable, scores, strict=True):
                        e.verification_mode = "three_way_nli"
                        e.nli = NLI(
                            entailment=score["entailment_score"],
                            contradiction=score["contradiction_score"],
                            neutral=score["neutral_score"],
                        )
                    if telemetry.providers[verifier_key] == "not_used":
                        telemetry.providers[verifier_key] = "healthy"
                except LocalNLIError as exc:
                    for e in usable:
                        e.verifier_error = str(exc)
                    failure(ProviderError(verifier_key, str(exc)))
        elif telemetry.embedding_status != "degraded":
            await asyncio.gather(
                *(verify_pair(c.text, e) for c, es in zip(claims, ranked, strict=True) for e in es)
            )
        else:
            # A failed relevance signal must not leave a lexical-only path to BLOCK.
            for es in ranked:
                for e in es:
                    e.verifier_error = "embedding_unavailable"
        telemetry.nli_latency_ms = elapsed(phase)
        telemetry.verifier_degraded = telemetry.providers[verifier_key] not in {"healthy", "not_used"}
        telemetry.verifier_status = (
            "degraded" if telemetry.verifier_degraded else telemetry.providers[verifier_key]
        )
        phase = perf_counter()
        if not local:
            for c, es in zip(claims, ranked, strict=True):
                for e in es:
                    e.mismatches = check(c.text, e.snippet)
                    e.deterministic_conflict = strong_conflict(c.text, e.snippet)
        results = [
            local_claim_result(i, c.text, es)
            if local
            else verify_claim(i, c.text, es, telemetry.verification_mode)
            for i, (c, es) in enumerate(zip(claims, ranked, strict=True))
        ]
        for claim, result in zip(claims, results, strict=True):
            result.source_sentence_index = claim.source_sentence_index
            result.source_quote = claim.source_quote
            result.contextualized = claim.contextualized
        if self.risk_model and not local:
            for result in results:
                result.risk_score = self.risk_model.predict(result.signals)
                result.verification_method += "+learned_risk_ranking"
        decision_failures = telemetry.provider_failures
        if telemetry.retrieval_ranking == "lexical_fallback":
            decision_failures = [
                error for error in decision_failures if not error.startswith(f"{embedding_key}: ")
            ]
        if local and decision_failures and not telemetry.claim_coverage_warning:
            verdict, reasons = "REVIEW", ["Evidence retrieval or local verification was incomplete"]
        else:
            verdict, reasons = response_verdict(
                results, request.threshold, telemetry.claim_coverage_warning, decision_failures
            )
        summary = Summary(
            total_verifiable_claims=len(results),
            supported=sum(c.status == "SUPPORTED" for c in results),
            contradicted=sum(c.status == "CONTRADICTED" for c in results),
            insufficient_evidence=sum(c.status == "INSUFFICIENT_EVIDENCE" for c in results),
        )
        telemetry.verification_latency_ms = elapsed(phase)
        telemetry.total_latency_ms = elapsed(started)
        response = InspectResponse(
            request_id=request_id,
            prompt=request.prompt,
            threshold=request.threshold,
            primary_response=generation.answer,
            verdict=verdict,
            risk_score=max(
                (c.risk_score for c in results), default=0.5 if telemetry.claim_coverage_warning else 0
            ),
            risk_score_kind="learned_uncalibrated_risk"
            if self.risk_model and not local
            else "heuristic_review_priority",
            claims=results,
            summary=summary,
            telemetry=telemetry,
            decision_reasons=reasons,
        )
        # SHADOW AUTHORITY INVARIANT: the production response is finalized first.
        # Only diagnostics are attached below; shadow output never enters response_verdict.
        phase = perf_counter()
        telemetry.shadow_model_status = self.shadow_verifier.status
        for result in results:
            result.rule_status = result.status
            try:
                result.shadow = self.shadow_verifier.observe(
                    result.text, result.status, result.evidence, telemetry.verification_mode
                )
            except Exception:
                result.shadow = ShadowDiagnostic(
                    rule_status=result.status,
                    error_code="shadow_inference_failed",
                    reason="Shadow inference failed; production rules remain authoritative.",
                )
            shadow = result.shadow
            if shadow is None:
                continue
            if shadow.model_status == "degraded":
                telemetry.shadow_model_status = "degraded"
            telemetry.shadow_feature_latency_ms += shadow.feature_latency_ms
            telemetry.shadow_inference_latency_ms += shadow.inference_latency_ms
            if shadow.status is not None:
                telemetry.shadow_claims_evaluated += 1
                telemetry.shadow_agreements += int(shadow.agree is True)
                telemetry.shadow_disagreements += int(shadow.agree is False)
                telemetry.shadow_supported_count += int(shadow.status == "SUPPORTED")
                telemetry.shadow_contradicted_count += int(shadow.status == "CONTRADICTED")
                telemetry.shadow_insufficient_count += int(shadow.status == "INSUFFICIENT_EVIDENCE")
                telemetry.rule_vs_shadow_conflict_count += int(
                    {result.status, shadow.status} == {"SUPPORTED", "CONTRADICTED"}
                )
            logger.info(
                json.dumps(
                    {
                        "event": "learned_shadow",
                        "request_id": request_id,
                        "claim_id": result.claim_id,
                        "rule_status": result.status,
                        "shadow_status": shadow.status,
                        "agree": shadow.agree,
                        "shadow_model_status": shadow.model_status,
                        "error_code": shadow.error_code,
                        "latency_ms": shadow.total_latency_ms,
                    }
                )
            )
        telemetry.learned_verifier_status = telemetry.shadow_model_status
        if telemetry.shadow_claims_evaluated:
            telemetry.shadow_agreement_rate = telemetry.shadow_agreements / telemetry.shadow_claims_evaluated
        telemetry.shadow_total_latency_ms = (
            (perf_counter() - phase) * 1000 if self.shadow_verifier.enabled else 0
        )
        telemetry.total_latency_ms = elapsed(started)
        return response
