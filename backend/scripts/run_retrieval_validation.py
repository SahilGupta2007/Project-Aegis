"""Frozen public-case comparison. No training, threshold selection, or HF inference."""

import argparse
import asyncio
import json
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from time import perf_counter

import httpx

from app.config import Settings
from app.evidence import WIKIPEDIA_API, WikipediaRetriever
from app.local_nli import MANIFEST, memory_bytes, sha256
from app.local_nli_experiment import LocalNLIExperiment
from app.local_nli_live import LocalNLILiveInspection
from app.local_nli_policy import EXPERIMENTAL_POLICY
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


def frozen_protocol(dataset):
    return {
        "version": "retrieval-comparison-v1",
        "cases_sha256": digest(dataset),
        "model_revision": MANIFEST["revision"],
        "nli_policy": asdict(EXPERIMENTAL_POLICY),
        "embedding_model": "@cf/baai/bge-small-en-v1.5",
        "pooling": "mean",
        "evidence_budget": 3,
        "wikipedia_request_limit_per_claim": 4,
        "seed": 42,
        "candidate_pool_limit": 24,
        "selection": "subject/relation coverage, then BGE; no NLI-based selection",
        "code_sha256": {
            name: sha256(ROOT / name)
            for name in (
                "app/experimental_retrieval.py",
                "app/evidence.py",
                "app/local_nli_policy.py",
                "app/local_nli_live.py",
                "app/local_nli.py",
                "app/providers.py",
                "app/pipeline.py",
                "app/verifier.py",
                "app/shadow.py",
                "benchmark_results/scifact_final_verifier/model_a_frozen.joblib",
            )
        },
    }


def freeze(path, value):
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != value:
            raise SystemExit("Frozen protocol mismatch; preserve results and start a separate experiment")
    else:
        write_json(path, value)


def cached_nli(experiment, cache, counts):
    original = experiment.model.predict_async

    async def predict(pairs, timeout):
        output = []
        for premise, hypothesis in pairs:
            key = digest(
                [
                    "nli",
                    MANIFEST["revision"],
                    MANIFEST["files"][MANIFEST["onnx_file"]]["sha256"],
                    experiment.model.max_length,
                    premise,
                    hypothesis,
                ]
            )
            row = cache.get(key)
            if row is None:
                row = (await original([(premise, hypothesis)], timeout))[0]
                cache.put(key, "local_nli_pair", row)
                counts["local_nli_pairs"] += 1
                output.append({**row, "cache_hit": False})
            else:
                counts["local_nli_cache_hits"] += 1
                output.append({**row, "cache_hit": True, "tokenization_ms": 0, "inference_ms": 0})
        return output

    experiment.model.predict_async = predict


def enrich_baseline(result, events, cache):
    trace = result["claims"][0]["retrieval_diagnostics"]
    trace["search_results"], trace["pages"], trace["warnings"] = [], [], []
    for event in events:
        if event["provider"] != "wikipedia" or event.get("error"):
            continue
        params = event["params"]
        raw = cache.get(digest(["GET", WIKIPEDIA_API, params])) or {}
        if params.get("list") == "search":
            trace["search_results"].append(
                {
                    "query": params["srsearch"],
                    "titles": [h["title"] for h in raw.get("query", {}).get("search", [])],
                }
            )
        else:
            trace["pages"].extend(
                {"title": page["title"], "extract_chars": len(page.get("extract", ""))}
                for page in raw.get("query", {}).get("pages", [])
            )
            if raw.get("warnings"):
                trace["warnings"].append(raw["warnings"])


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("development", "held_out", "all"), default="development")
    parser.add_argument("--report-only", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    dataset = json.loads((RESULTS / "validation_cases.json").read_text(encoding="utf-8"))
    freeze(RESULTS / "protocol.json", frozen_protocol(dataset))
    predictions = RESULTS / "predictions.jsonl"
    rows = (
        [json.loads(line) for line in predictions.read_text(encoding="utf-8").splitlines()]
        if predictions.exists()
        else []
    )
    if args.report_only:
        write_json(RESULTS / "summary.json", summarize(rows, dataset))
        return
    settings = Settings(aegis_local_nli_enabled=True, max_evidence_per_claim=3)
    if (
        settings.backend_env != "development"
        or settings.aegis_embedding_provider != "cloudflare"
        or settings.cloudflare_embedding_pooling != "mean"
    ):
        raise SystemExit("Requires development, Cloudflare BGE, and frozen mean pooling")
    cache = BenchmarkCache(CACHE)
    counts = Counter()
    session = datetime.now(timezone.utc).isoformat()
    started = perf_counter()
    try:
        async with httpx.AsyncClient(
            timeout=settings.request_timeout_seconds, follow_redirects=False
        ) as client:
            transport = CachedTransport(client, settings, cache)
            experiment = LocalNLIExperiment(settings)
            cached_nli(experiment, cache, counts)
            runner = LocalNLILiveInspection(
                experiment,
                Pipeline(CachedModels(transport, settings), WikipediaRetriever(transport), settings),
            )
            try:
                if args.smoke:
                    smoke = []
                    for case in dataset["cases"]:
                        if "question" not in case:
                            continue
                        result = await runner.inspect(case["question"], case["id"], "candidate_v1")
                        smoke.append({"id": case["id"], "result": result})
                        write_json(RESULTS / "live_questions.json", smoke)
                        if result["provider_failures"]:
                            break
                else:
                    completed = {(row["id"], row["strategy"]) for row in rows}
                    for case in dataset["cases"]:
                        if args.split != "all" and case["split"] != args.split:
                            continue
                        for strategy in ("baseline", "candidate_v1"):
                            if (case["id"], strategy) in completed:
                                continue
                            before, local_before, marker = (
                                transport.counts.copy(),
                                counts.copy(),
                                len(transport.events),
                            )
                            result = await runner.inspect_predefined_claim(
                                case["claim"], case["id"], strategy
                            )
                            if strategy == "baseline":
                                enrich_baseline(result, transport.events[marker:], cache)
                            if result["provider_failures"]:
                                write_json(
                                    RESULTS / "stopped.json",
                                    {
                                        "id": case["id"],
                                        "strategy": strategy,
                                        "failures": result["provider_failures"],
                                        "events": transport.events[marker:],
                                    },
                                )
                                raise SystemExit(
                                    "Provider failure; cache and completed predictions preserved"
                                )
                            row = {
                                "id": case["id"],
                                "strategy": strategy,
                                "session": session,
                                "accounting": dict((transport.counts - before) + (counts - local_before)),
                                "result": result,
                            }
                            with predictions.open("a", encoding="utf-8") as stream:
                                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                            rows.append(row)
                            write_json(RESULTS / "summary.json", summarize(rows, dataset))
                            print(
                                case["id"],
                                strategy,
                                result["claims"][0]["experimental_status"],
                                "candidates",
                                result["claims"][0]["retrieval_diagnostics"]["candidate_count"],
                                flush=True,
                            )
            finally:
                experiment.model.close()
                event = {
                    "session": session,
                    "accounting": dict(transport.counts + counts),
                    "events": transport.events,
                    "wall_seconds": perf_counter() - started,
                    "memory_bytes": memory_bytes(),
                }
                with (RESULTS / "provider_accounting.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(event) + "\n")
    finally:
        cache.close()


if __name__ == "__main__":
    asyncio.run(main())
