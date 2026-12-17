"""Isolate valid TextExtracts calls while retaining baseline search, ranking and policy."""

import argparse
import asyncio
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import httpx

from app.config import Settings
from app.corrected_experimental_retrieval import CorrectedExtractWikipediaRetriever
from app.local_nli import memory_bytes, sha256
from app.local_nli_experiment import LocalNLIExperiment
from app.local_nli_live import LocalNLILiveInspection
from app.pipeline import Pipeline
from benchmarks.cache import BenchmarkCache
from benchmarks.retrieval_validation import (
    CACHE,
    RESULTS,
    ROOT,
    CachedModels,
    CachedTransport,
    digest,
    summarize,
    write_json,
)
from scripts.run_retrieval_validation import cached_nli, enrich_baseline, freeze

OUT = RESULTS.parent / "retrieval_isolation"
STRATEGY = "baseline_corrected_extract"


def protocol(dataset, original_predictions: Path):
    return {
        "version": "retrieval-isolation-v1",
        "cases_sha256": digest(dataset),
        "original_predictions_sha256": sha256(original_predictions),
        "original_protocol_sha256": sha256(RESULTS / "protocol.json"),
        "corrected_retriever_sha256": sha256(ROOT / "app/corrected_experimental_retrieval.py"),
        "baseline_retriever_sha256": sha256(ROOT / "app/evidence.py"),
        "policy_sha256": sha256(ROOT / "app/local_nli_policy.py"),
        "experimental_live_sha256": sha256(ROOT / "app/local_nli_live.py"),
        "embedding_model": "@cf/baai/bge-small-en-v1.5",
        "pooling": "mean",
        "evidence_budget": 3,
        "wikipedia_max_requests_per_case": 4,
    }


def summaries(dataset, historical, corrected):
    corrected_as_baseline = [{**row, "strategy": "baseline"} for row in corrected]
    old = summarize(historical, dataset)
    new = summarize(corrected_as_baseline, dataset)
    return {
        split: {
            "baseline_original": old[split].get("baseline"),
            STRATEGY: new[split].get("baseline"),
            "candidate_v1_original": old[split].get("candidate_v1"),
        }
        for split in ("development", "held_out", "all")
    }


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("development", "held_out", "all"), default="development")
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()
    dataset = json.loads((RESULTS / "validation_cases.json").read_text(encoding="utf-8"))
    historical_path = RESULTS / "predictions.jsonl"
    historical = [json.loads(line) for line in historical_path.read_text(encoding="utf-8").splitlines()]
    expected = {
        (case["id"], strategy) for case in dataset["cases"] for strategy in ("baseline", "candidate_v1")
    }
    if {(row["id"], row["strategy"]) for row in historical} != expected:
        raise SystemExit("Historical 72-row comparison is incomplete or different")
    freeze(OUT / "protocol.json", protocol(dataset, historical_path))
    predictions = OUT / "predictions.jsonl"
    rows = (
        [json.loads(line) for line in predictions.read_text(encoding="utf-8").splitlines()]
        if predictions.exists()
        else []
    )
    if args.report_only:
        write_json(OUT / "summary.json", summaries(dataset, historical, rows))
        return
    settings = Settings(aegis_local_nli_enabled=True, max_evidence_per_claim=3)
    if (
        settings.backend_env != "development"
        or settings.aegis_embedding_provider != "cloudflare"
        or settings.cloudflare_embedding_pooling != "mean"
    ):
        raise SystemExit("Requires development, Cloudflare BGE and frozen mean pooling")
    counts = Counter()
    cache = BenchmarkCache(CACHE)
    session, started = datetime.now(timezone.utc).isoformat(), perf_counter()
    try:
        async with httpx.AsyncClient(
            timeout=settings.request_timeout_seconds, follow_redirects=False
        ) as client:
            transport = CachedTransport(client, settings, cache)
            experiment = LocalNLIExperiment(settings)
            cached_nli(experiment, cache, counts)
            runner = LocalNLILiveInspection(
                experiment,
                Pipeline(
                    CachedModels(transport, settings), CorrectedExtractWikipediaRetriever(transport), settings
                ),
            )
            try:
                completed = {row["id"] for row in rows}
                for case in dataset["cases"]:
                    if (args.split != "all" and case["split"] != args.split) or case["id"] in completed:
                        continue
                    before, local_before, marker = (
                        transport.counts.copy(),
                        counts.copy(),
                        len(transport.events),
                    )
                    result = await runner.inspect_predefined_claim(case["claim"], case["id"], "baseline")
                    enrich_baseline(result, transport.events[marker:], cache)
                    result["retrieval_strategy"] = STRATEGY
                    result["claims"][0]["retrieval_diagnostics"]["strategy"] = STRATEGY
                    if result["provider_failures"]:
                        write_json(
                            OUT / "stopped.json",
                            {
                                "id": case["id"],
                                "failures": result["provider_failures"],
                                "events": transport.events[marker:],
                            },
                        )
                        raise SystemExit("Provider failure; completed rows and cache preserved")
                    row = {
                        "id": case["id"],
                        "strategy": STRATEGY,
                        "session": session,
                        "accounting": dict((transport.counts - before) + (counts - local_before)),
                        "result": result,
                    }
                    with predictions.open("a", encoding="utf-8") as stream:
                        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                    rows.append(row)
                    write_json(OUT / "summary.json", summaries(dataset, historical, rows))
                    print(case["id"], result["claims"][0]["experimental_status"], flush=True)
            finally:
                experiment.model.close()
                with (OUT / "provider_accounting.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(
                        json.dumps(
                            {
                                "session": session,
                                "accounting": dict(transport.counts + counts),
                                "events": transport.events,
                                "wall_seconds": perf_counter() - started,
                                "memory_bytes": memory_bytes(),
                            }
                        )
                        + "\n"
                    )
    finally:
        cache.close()


if __name__ == "__main__":
    asyncio.run(main())
