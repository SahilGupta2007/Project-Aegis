"""Explicit real-model semantic/CPU probe. Never part of ordinary unit tests."""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
from pathlib import Path
from time import perf_counter, process_time

from app.local_nli import MANIFEST, LocalNLI, LocalNLIError, memory_bytes
from benchmarks.local_nli import aggregate
from benchmarks.metrics import percentile

OUTPUT = Path(__file__).resolve().parents[1] / "benchmark_results" / "local_nli_experiment"


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def service_probe() -> None:
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    settings = Settings(
        _env_file=None,
        aegis_local_nli_enabled=True,
        aegis_learned_verifier_mode="shadow",
        aegis_embedding_provider="cloudflare",
    )
    baseline = memory_bytes()
    payload = {
        "claim": "The Eiffel Tower opened in 1889.",
        "evidence": [
            {
                "text": "The Eiffel Tower opened in 1889.",
                "source": "synthetic diagnostic",
                "independent": True,
            }
        ],
    }
    with TestClient(create_app(settings), base_url="http://localhost", client=("127.0.0.1", 50000)) as client:
        startup = memory_bytes()
        started = perf_counter()
        first = client.post("/api/experimental/local-nli", json=payload)
        cold_ms = (perf_counter() - started) * 1000
        first.raise_for_status()
        results = []
        model = client.app.state.local_nli_experiment.model
        for size in (1, 3):
            timings = []
            body = {**payload, "evidence": payload["evidence"] * size}
            for _ in range(20):
                started = perf_counter()
                response = client.post("/api/experimental/local-nli", json=body)
                response.raise_for_status()
                timings.append((perf_counter() - started) * 1000)
                assert client.app.state.local_nli_experiment.model is model
            results.append(
                {
                    "evidence_pairs": size,
                    "p50_ms": percentile(timings, 0.5),
                    "p90_ms": percentile(timings, 0.9),
                    "p95_ms": percentile(timings, 0.95),
                }
            )
        report = {
            "baseline": baseline,
            "startup_with_shadow": startup,
            "after_repeated_requests": memory_bytes(),
            "cold_request_ms": cold_ms,
            "model_load_ms": model.load_ms,
            "latency": results,
            "response": first.json(),
            "production_path_called": False,
            "remote_inference_requests": 0,
        }
        write_json(OUTPUT / "service_performance.json", report)
        if report["after_repeated_requests"]["peak_rss"] >= 1_000_000_000:
            raise LocalNLIError("memory_limit_exceeded")
        print(
            json.dumps(
                {"cold_ms": cold_ms, "memory": report["after_repeated_requests"], "latency": results},
                indent=2,
            )
        )


CASES = [
    ("exact", "The Eiffel Tower opened in 1889.", "The Eiffel Tower opened in 1889.", "SUPPORTED"),
    (
        "paraphrase",
        "Alexander Fleming discovered penicillin in 1928.",
        "Penicillin was discovered by Fleming in 1928.",
        "SUPPORTED",
    ),
    ("wrong_date", "The Eiffel Tower opened in 1889.", "The Eiffel Tower opened in 1989.", "CONTRADICTED"),
    (
        "entity",
        "Alexander Fleming discovered penicillin.",
        "Marie Curie discovered penicillin.",
        "CONTRADICTED",
    ),
    ("negation", "The drug reduced symptoms.", "The drug did not reduce symptoms.", "CONTRADICTED"),
    (
        "neutral",
        "The Eiffel Tower opened in 1889.",
        "The Eiffel Tower is repainted every five years.",
        "INSUFFICIENT_EVIDENCE",
    ),
    (
        "number",
        "The trial included 100 participants.",
        "The trial included 200 participants.",
        "CONTRADICTED",
    ),
    ("direction", "The experiment increased accuracy.", "The experiment decreased accuracy.", "CONTRADICTED"),
    ("location", "Marie Curie was born in Warsaw.", "Marie Curie was born in Paris.", "CONTRADICTED"),
    (
        "compound",
        "Marie Curie was born in Warsaw.",
        "Marie Curie was born in Warsaw and won two Nobel Prizes.",
        "INSUFFICIENT_EVIDENCE",
    ),
    (
        "multi_sentence",
        "Marie Curie was born in Warsaw. She won two Nobel Prizes.",
        "Marie Curie was born in Warsaw and won two Nobel Prizes.",
        "SUPPORTED",
    ),
    (
        "ambiguous",
        "The report says the treatment might work, but the results are inconclusive.",
        "The treatment works.",
        "INSUFFICIENT_EVIDENCE",
    ),
    (
        "hedged",
        "The drug may reduce symptoms in some patients.",
        "The drug definitely reduces symptoms in all patients.",
        "INSUFFICIENT_EVIDENCE",
    ),
]


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    before = memory_bytes()
    model = LocalNLI()
    try:
        model.load()
        loaded = memory_bytes()
        sanity = []
        for name, premise, hypothesis, expected in CASES:
            result = model.predict([(premise, hypothesis)])[0]
            sanity.append(
                {
                    "case": name,
                    "premise": premise,
                    "hypothesis": hypothesis,
                    "expected_semantic_relation": expected,
                    **result,
                }
            )
        # Missing evidence has no invented score; conflicting passages retain their separate scores.
        sanity.append({"case": "missing", "scores": None, "aggregate": aggregate("X happened.", [], None)})
        conflict_pairs = [
            ("The Eiffel Tower opened in 1889.", "The Eiffel Tower opened in 1889."),
            ("The Eiffel Tower opened in 1989.", "The Eiffel Tower opened in 1889."),
        ]
        conflict = [
            {"snippet": premise, "local_nli": signal}
            for (premise, _), signal in zip(conflict_pairs, model.predict(conflict_pairs), strict=True)
        ]
        sanity.append(
            {
                "case": "conflicting",
                "evidence": conflict,
                "raw_aggregation": aggregate(conflict_pairs[0][1], conflict, None),
            }
        )
        write_json(OUTPUT / "sanity_results.json", {"cases": sanity})
        performance = []
        for target in (32, 128, 240):
            premise = "The clinical study found improved patient outcomes. " * (target // 10)
            hypothesis = "The clinical study improved patient outcomes."
            for batch in (1, 4):
                durations, tokenizer, inference = [], [], []
                model.predict([(premise, hypothesis)] * batch)
                start_cpu, start_wall = process_time(), perf_counter()
                for _ in range(20):
                    start = perf_counter()
                    results = model.predict([(premise, hypothesis)] * batch)
                    durations.append((perf_counter() - start) * 1000)
                    tokenizer.append(results[0]["tokenization_ms"])
                    inference.append(results[0]["inference_ms"])
                wall, cpu = perf_counter() - start_wall, process_time() - start_cpu
                performance.append(
                    {
                        "tokens_per_pair": results[0]["token_count"],
                        "batch": batch,
                        "repeats": 20,
                        "wall_ms": {
                            "p50": percentile(durations, 0.5),
                            "p90": percentile(durations, 0.9),
                            "p95": percentile(durations, 0.95),
                        },
                        "tokenization_mean_ms": statistics.fmean(tokenizer),
                        "inference_mean_ms": statistics.fmean(inference),
                        "cpu_seconds": cpu,
                        "wall_seconds": wall,
                        "cpu_utilization_one_core_percent": 100 * cpu / wall,
                        "memory": memory_bytes(),
                    }
                )
        repeated = memory_bytes()
        from app.config import Settings
        from app.main import create_app
        from app.shadow import ShadowVerifier

        create_app(Settings(_env_file=None))
        backend = memory_bytes()
        shadow = ShadowVerifier(Settings(_env_file=None, aegis_learned_verifier_mode="shadow"))
        combined = memory_bytes()
        report = {
            "hardware": {
                "platform": platform.platform(),
                "machine": platform.machine(),
                "logical_cpu_count": os.cpu_count(),
                "cpu_description": platform.processor(),
                "avx2": True,
            },
            "model": MANIFEST,
            "load_ms": model.load_ms,
            "threads": model.threads,
            "memory": {
                "before_model_imports": before,
                "loaded": loaded,
                "after_repeated_inference": repeated,
                "with_backend_imports": backend,
                "with_shadow_model": combined,
            },
            "shadow_status": shadow.status,
            "performance": performance,
            "resource_limit_exceeded": combined["peak_rss"] >= 1_000_000_000,
        }
        write_json(OUTPUT / "performance.json", report)
        if report["resource_limit_exceeded"]:
            raise LocalNLIError("memory_limit_exceeded")
        print(
            json.dumps(
                {
                    "load_ms": model.load_ms,
                    "peak_rss": combined["peak_rss"],
                    "shadow": shadow.status,
                    "sanity_matches": sum(
                        c.get("predicted_nli_class") == c.get("expected_semantic_relation")
                        for c in sanity
                        if "expected_semantic_relation" in c
                    ),
                },
                indent=2,
            )
        )
    except LocalNLIError as exc:
        print(f"Probe failed: {exc}")
        raise
    finally:
        model.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--service",
        action="store_true",
        help="Probe the separate development endpoint with shadow Model A loaded",
    )
    if parser.parse_args().service:
        service_probe()
    else:
        main()
