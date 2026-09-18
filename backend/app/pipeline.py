import asyncio
from time import perf_counter

import numpy as np

from app.config import Settings
from app.deterministic import check, strong_conflict
from app.evidence import EvidenceRetriever, context_evidence
from app.providers import ModelProvider, ProviderError
from app.research import RiskModel
from app.schemas import NLI, Evidence, InspectRequest, InspectResponse, Summary, Telemetry
from app.text import coverage, looks_factual
from app.verifier import response_verdict, verify_claim


def elapsed(start: float) -> float:
    return round((perf_counter() - start) * 1000, 2)


class Pipeline:
    def __init__(
        self,
        models: ModelProvider,
        retriever: EvidenceRetriever,
        settings: Settings,
        risk_model: RiskModel | None = None,
    ) -> None:
        self.models, self.retriever, self.settings = models, retriever, settings
        self.risk_model = risk_model

    async def inspect(self, request: InspectRequest, request_id: str) -> InspectResponse:
        started = phase = perf_counter()
        telemetry = Telemetry(
            verification_mode=self.models.verification_mode,
            verifier_model=self.settings.hf_nli_model,
        )
        generation, limited = await self.models.generate(request.prompt)
        telemetry.generation_latency_ms = elapsed(phase)
        telemetry.providers["groq"] = "healthy"
        phase = perf_counter()
        extracted = [c for c in generation.claims if c.verifiable and c.claim_type == "factual"]
        claims = extracted[: self.settings.max_claims]
        ratio, warning = coverage(generation.answer, [c.text for c in claims])
        # A generator cannot clear a factual-looking response by marking every claim non-verifiable.
        suspicious_filter = any(looks_factual(c.text) for c in generation.claims if c not in claims)
        telemetry.claim_limit_reached = limited or len(extracted) > len(claims)
        telemetry.claim_coverage_ratio = ratio
        telemetry.claim_coverage_warning = warning or suspicious_filter or telemetry.claim_limit_reached
        telemetry.coverage_latency_ms = elapsed(phase)

        def failure(exc: ProviderError) -> None:
            telemetry.providers[exc.provider] = exc.code
            message = f"{exc.provider}: {exc.code}"
            if message not in telemetry.provider_failures:
                telemetry.provider_failures.append(message)

        async def retrieve(text: str) -> list[Evidence]:
            found = context_evidence(request.context, text)
            try:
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
            return sorted(unique.values(), key=lambda e: e.retrieval_score, reverse=True)[:6]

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
                telemetry.providers["huggingface_embeddings"] = "healthy"
            except ProviderError as exc:
                failure(exc)
        telemetry.embedding_latency_ms = elapsed(phase)
        ranked = [
            sorted(es, key=lambda e: e.retrieval_score, reverse=True)[: self.settings.max_evidence_per_claim]
            for es in candidates
        ]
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

        await asyncio.gather(
            *(verify_pair(c.text, e) for c, es in zip(claims, ranked, strict=True) for e in es)
        )
        telemetry.nli_latency_ms = elapsed(phase)
        telemetry.verifier_degraded = telemetry.providers["huggingface_nli"] not in {"healthy", "not_used"}
        telemetry.verifier_status = (
            "degraded" if telemetry.verifier_degraded else telemetry.providers["huggingface_nli"]
        )
        phase = perf_counter()
        for c, es in zip(claims, ranked, strict=True):
            for e in es:
                e.mismatches = check(c.text, e.snippet)
                e.deterministic_conflict = strong_conflict(c.text, e.snippet)
        results = [
            verify_claim(i, c.text, es, telemetry.verification_mode)
            for i, (c, es) in enumerate(zip(claims, ranked, strict=True))
        ]
        if self.risk_model:
            for result in results:
                result.risk_score = self.risk_model.predict(result.signals)
                result.verification_method += "+learned_risk_ranking"
        verdict, reasons = response_verdict(
            results, request.threshold, telemetry.claim_coverage_warning, telemetry.provider_failures
        )
        summary = Summary(
            total_verifiable_claims=len(results),
            supported=sum(c.status == "SUPPORTED" for c in results),
            contradicted=sum(c.status == "CONTRADICTED" for c in results),
            insufficient_evidence=sum(c.status == "INSUFFICIENT_EVIDENCE" for c in results),
        )
        telemetry.verification_latency_ms = elapsed(phase)
        telemetry.total_latency_ms = elapsed(started)
        return InspectResponse(
            request_id=request_id,
            prompt=request.prompt,
            threshold=request.threshold,
            primary_response=generation.answer,
            verdict=verdict,
            risk_score=max(
                (c.risk_score for c in results), default=0.5 if telemetry.claim_coverage_warning else 0
            ),
            risk_score_kind="learned_uncalibrated_risk" if self.risk_model else "heuristic_review_priority",
            claims=results,
            summary=summary,
            telemetry=telemetry,
            decision_reasons=reasons,
        )
