"""Optional local footprint probe and three public end-to-end smoke cases."""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import hashlib
import json
import os
import statistics
from collections import Counter
from pathlib import Path

import httpx
import numpy as np

from app.config import Settings
from app.evidence import WikipediaRetriever
from app.pipeline import Pipeline
from app.providers import (
    ExtractionDiagnostics,
    ProviderError,
    RemoteModels,
    Transport,
    sanitized_rate_limit_headers,
)
from app.schemas import AtomicClaim, BinaryEntailment, Evidence, Generation, InspectRequest
from app.shadow import ShadowVerifier

CASES = {
    "eiffel": "In what year did the Eiffel Tower open?",
    "fleming": "Who discovered penicillin?",
    "mars": "Who was the first person to walk on Mars?",
}
OUTPUT = Path(__file__).resolve().parents[1] / "benchmark_results" / "shadow_integration"


class TimingModels:
    verification_mode = "binary_entailment"

    async def generate(self, _prompt):
        answer = "The Eiffel Tower opened in 1889."
        return Generation(
            answer=answer,
            claims=[
                AtomicClaim(
                    text=answer,
                    verifiable=True,
                    claim_type="factual",
                    source_sentence_index=None,
                    source_quote=None,
                    contextualized=False,
                )
            ],
        ), ExtractionDiagnostics()

    async def embed(self, texts):
        return np.tile([1.0, 0.0], (len(texts), 1))

    async def verify(self, _premise, _hypothesis):
        return BinaryEntailment(evidence_support_score=0.95)


class TimingRetriever:
    async def retrieve(self, _text):
        return [
            Evidence(
                source_name="Timing fixture",
                title="Tower",
                snippet="The Eiffel Tower opened in 1889.",
            )
        ]


def rss_bytes() -> int | None:
    if os.name != "nt":
        return None
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t)
            for name in ("peak_rss", "rss", "qpp", "pp", "qnpp", "npp", "pagefile", "peak_pagefile")
        ]

    kernel, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), wintypes.DWORD]
    value = Counters()
    value.cb = ctypes.sizeof(value)
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(value), value.cb):
        return None
    return value.rss


async def run(live: bool) -> None:
    settings = Settings(aegis_learned_verifier_mode="shadow", aegis_primary_verifier="huggingface_legacy")
    before = rss_bytes()
    shadow = ShadowVerifier(settings)
    after = rss_bytes()
    # Timing probe uses mocked signal values, not another provider request or performance evaluation.
    evidence = [
        Evidence(
            source_name="Timing fixture",
            title="Tower",
            snippet="The Eiffel Tower opened in 1889.",
            retrieval_score=0.9,
            ranking_method="embedding",
            evidence_support_score=0.95,
            verification_mode="binary_entailment",
        )
    ]
    timing = [
        shadow.observe("The Eiffel Tower opened in 1889.", "SUPPORTED", evidence, "binary_entailment")
        for _ in range(30)
    ]
    mock_pipeline = Pipeline(TimingModels(), TimingRetriever(), settings, shadow_verifier=shadow)
    pipeline_timing = [
        (await mock_pipeline.inspect(InspectRequest(prompt=CASES["eiffel"]), f"timing-{number}")).telemetry
        for number in range(30)
    ]
    measurement = {
        "model_status": shadow.status,
        "model_error": shadow.error_code,
        "artifact_bytes": shadow.artifact_bytes,
        "load_latency_ms": shadow.load_latency_ms,
        "process_rss_before_load_bytes": before,
        "process_rss_after_load_bytes": after,
        "process_rss_delta_bytes": after - before if after is not None and before is not None else None,
        "memory_disclosure": "Includes optional scikit-learn imports and process initialization, not model bytes alone.",
        "timing_probe": "30 local observations using mocked compatible remote signals; no accuracy evaluation",
        "timing_mean_ms": {
            name: statistics.fmean(getattr(item, name) for item in timing)
            for name in ("feature_latency_ms", "inference_latency_ms", "total_latency_ms")
        },
        "mocked_pipeline_timing_mean_ms": {
            name: statistics.fmean(getattr(item, name) for item in pipeline_timing)
            for name in (
                "shadow_feature_latency_ms",
                "shadow_inference_latency_ms",
                "shadow_total_latency_ms",
            )
        },
        "live_cases": [],
        "provider_response_counts": {},
        "quota_events": [],
    }
    comparisons = []
    counts: Counter[str] = Counter()

    async def count_response(response: httpx.Response):
        provider = (
            "groq"
            if "groq.com" in response.url.host
            else "huggingface"
            if "huggingface.co" in response.url.host
            else "wikimedia"
        )
        counts[f"{provider}:{response.status_code}"] += 1
        if response.status_code in {402, 429}:
            measurement["quota_events"].append(
                {
                    "provider": provider,
                    "http_status": response.status_code,
                    "headers": sanitized_rate_limit_headers(response.headers),
                }
            )

    if live:
        async with httpx.AsyncClient(
            timeout=settings.request_timeout_seconds,
            follow_redirects=False,
            event_hooks={"response": [count_response]},
        ) as client:
            transport = Transport(client, settings)
            pipeline = Pipeline(
                RemoteModels(transport, settings),
                WikipediaRetriever(transport),
                settings,
                shadow_verifier=shadow,
            )
            for name, prompt in CASES.items():
                try:
                    result = await pipeline.inspect(InspectRequest(prompt=prompt), f"shadow-smoke-{name}")
                    measurement["live_cases"].append({"case": name, **result.model_dump(mode="json")})
                    for claim in result.claims:
                        comparisons.append(
                            {
                                "request_id": result.request_id,
                                "claim_id": claim.claim_id,
                                "claim_text_sha256": hashlib.sha256(claim.text.encode()).hexdigest(),
                                "rule_status": claim.status,
                                "rule_signals": claim.signals.model_dump(),
                                "shadow": claim.shadow.model_dump(mode="json") if claim.shadow else None,
                                "provider_health": result.telemetry.providers,
                                "total_latency_ms": result.telemetry.total_latency_ms,
                            }
                        )
                    if measurement["quota_events"]:
                        break
                except ProviderError as error:
                    measurement["live_cases"].append(
                        {
                            "case": name,
                            "provider_error": str(error),
                            "retry_after_seconds": error.retry_after_seconds,
                            "rate_limit_metadata": error.rate_limit_metadata,
                        }
                    )
                    break
    measurement["provider_response_counts"] = dict(counts)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    destination = OUTPUT / ("smoke_results.json" if live else "footprint_results.json")
    destination.write_text(json.dumps(measurement, indent=2) + "\n", encoding="utf-8")
    # Explicitly invoked development collection only; regular requests create no comparison dataset.
    if live:
        (OUTPUT / "shadow_comparisons.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in comparisons), encoding="utf-8"
        )
    print(json.dumps(measurement, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Explicitly run the three public provider smoke cases"
    )
    asyncio.run(run(parser.parse_args().live))
