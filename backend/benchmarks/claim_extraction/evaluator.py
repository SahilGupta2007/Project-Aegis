from __future__ import annotations

from time import perf_counter

from app.providers import ProviderError, RemoteModels
from benchmarks.claim_extraction.dataset import ClaimExtractionRecord
from benchmarks.claim_extraction.matcher import match_claims
from benchmarks.claim_extraction.metrics import duplicate_indices, suspicious_extraction


async def evaluate(models: RemoteModels, record: ClaimExtractionRecord) -> dict:
    started = perf_counter()
    try:
        extraction, diagnostics = await models.extract_claims("", record.text)
        factual = [
            claim.model_dump()
            for claim in extraction.claims
            if claim.verifiable and claim.claim_type == "factual"
        ]
        predicted = [claim["text"] for claim in factual]
        return {
            "example_id": record.example_id,
            "source": record.source,
            "source_text": record.text,
            "target_sentence": record.target_sentence,
            "gold_claims": list(record.gold_claims),
            "predicted_claims": factual,
            "gold_claim_count": len(record.gold_claims),
            "predicted_claim_count": len(predicted),
            "matching": match_claims(list(record.gold_claims), predicted),
            "duplicate_indices": duplicate_indices(predicted),
            "suspicious_warnings": suspicious_extraction(record.text, factual),
            "retry_count": diagnostics.retry_count,
            "structured_output_failures": diagnostics.structured_output_failures,
            "grounding_warning": diagnostics.grounding_warning,
            "discarded_claim_count": diagnostics.discarded_claim_count,
            "discard_reasons": list(diagnostics.discard_reasons),
            "provenance_failure_count": diagnostics.provenance_failures,
            "provenance_repair_count": diagnostics.provenance_repairs,
            "ungrounded_claim_count": diagnostics.ungrounded_claim_count,
            "failure_categories": list(diagnostics.failure_categories),
            "extraction_mode": diagnostics.extraction_mode,
            "first_pass_success": diagnostics.first_pass_success,
            "retry_success": diagnostics.retry_success,
            "contextualized_claim_count": sum(claim["contextualized"] for claim in factual),
            "extraction_failed": diagnostics.extraction_failed,
            "request_count": diagnostics.request_count,
            "claim_limit_reached": diagnostics.limited,
            "provider_error": None,
            "rate_limit_metadata": models.http.last_rate_limit_metadata.get("groq", {}),
            "latency_ms": round((perf_counter() - started) * 1000, 2),
        }
    except ProviderError as exc:
        return {
            "example_id": record.example_id,
            "source": record.source,
            "source_text": record.text,
            "target_sentence": record.target_sentence,
            "gold_claims": list(record.gold_claims),
            "gold_claim_count": len(record.gold_claims),
            "predicted_claims": [],
            "predicted_claim_count": 0,
            "provider_error": f"{exc.provider}: {exc.code}",
            "retry_after_seconds": exc.retry_after_seconds,
            "rate_limit_metadata": exc.rate_limit_metadata,
            "request_count": 1,
            "latency_ms": round((perf_counter() - started) * 1000, 2),
        }
