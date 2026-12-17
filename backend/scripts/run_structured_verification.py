"""Frozen 30-case, resumable evaluation; public Wikidata, existing free NLI, no generation."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx
import numpy as np

from app.config import Settings
from app.evidence import WikipediaRetriever
from app.local_nli import memory_bytes
from app.local_nli_experiment import LocalNLIExperiment
from app.local_nli_live import LocalNLILiveInspection
from app.pipeline import Pipeline
from app.providers import ProviderError
from app.structured_verification import (
    POLICY_VERSION,
    StructuredVerifier,
    WikidataProvider,
    combined_status,
    disagreement,
    parse_claim,
)
from benchmarks.cache import BenchmarkCache
from benchmarks.retrieval_validation import CachedModels, CachedTransport
from benchmarks.structured_transport import WikidataCacheTransport, append_record, read_records, utc_now

ROOT = Path(__file__).resolve().parents[1]
RESULTS_ROOT = ROOT / "benchmark_results/structured_verification"
OUTPUT = RESULTS_ROOT / "evaluation_final"


def save(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def metrics(rows, key):
    predictions = [row[key] for row in rows]
    support = sum(p == "SUPPORTED" for p in predictions)
    contra = sum(p == "CONTRADICTED" for p in predictions)
    true_support = sum(row["label"] == "SUPPORTED" and row[key] == "SUPPORTED" for row in rows)
    true_contra = sum(row["label"] == "CONTRADICTED" and row[key] == "CONTRADICTED" for row in rows)
    return {
        "denominator": len(rows),
        "resolved": support + contra,
        "supported_predictions": support,
        "supported_correct": true_support,
        "supported_precision": true_support / support if support else None,
        "contradicted_predictions": contra,
        "contradicted_correct": true_contra,
        "contradicted_precision": true_contra / contra if contra else None,
        "false_supports": support - true_support,
        "false_contradictions": contra - true_contra,
        "abstentions": len(rows) - support - contra,
        "abstention_rate": (len(rows) - support - contra) / len(rows) if rows else None,
        "supported_recall": true_support / sum(r["label"] == "SUPPORTED" for r in rows)
        if any(r["label"] == "SUPPORTED" for r in rows)
        else None,
        "contradicted_recall": true_contra / sum(r["label"] == "CONTRADICTED" for r in rows)
        if any(r["label"] == "CONTRADICTED" for r in rows)
        else None,
    }


def completed(row):
    return structured_completed(row) and nli_completed(row)


def structured_completed(row):
    return row["structured"]["status"] not in {"STRUCTURED_ERROR", "STRUCTURED_NOT_EVALUATED"}


def nli_completed(row):
    return bool(row.get("nli")) and not nli_blocking_failures(row["nli"])


def nli_blocking_failures(result):
    # Overlength is the frozen policy's safe abstention, not a transient provider outage.
    return [f for f in result.get("provider_failures", []) if f != "local_nli: input_too_long_no_truncation"]


def component_completed(row, component):
    return (
        completed(row)
        if component == "both"
        else structured_completed(row)
        if component == "structured"
        else nli_completed(row)
    )


def latest_attempts(rows):
    latest = {}
    for row in rows:
        if row["id"] in latest and completed(latest[row["id"]]):
            raise ValueError("A completed frozen case was recomputed")
        latest[row["id"]] = row
    return list(latest.values())


def summarize(rows):
    valid = [r for r in rows if completed(r)]
    if len(valid) != 30:
        return {
            "target": 30,
            "attempted_cases": len(rows),
            "structured_attempted": sum(
                r["structured"]["status"] != "STRUCTURED_NOT_EVALUATED" for r in rows
            ),
            "completed": len(valid),
            "complete": False,
            "provider_error_ids": [
                r["id"]
                for r in rows
                if r["structured"]["status"] == "STRUCTURED_ERROR" or nli_blocking_failures(r["nli"])
            ],
            "metrics": None,
            "structured_completed": sum(structured_completed(r) for r in rows),
            "nli_completed": sum(nli_completed(r) for r in rows),
            "nli_full_sample_metrics": metrics(rows, "nli_label")
            if len(rows) == 30 and all(nli_completed(r) for r in rows)
            else None,
            "note": "No partial structured-vs-NLI comparison. Complete NLI metrics are separate; unattempted structured cases are not abstentions.",
        }
    eligible = [r for r in rows if r["eligible"]]
    return {
        "completed": len(rows),
        "complete": True,
        "target": 30,
        "eligible": len(eligible),
        "authorship": "developer-authored references; not independent human annotation",
        "all_claims": {
            name: metrics(rows, name) for name in ("structured_label", "nli_label", "combined_label")
        },
        "eligible_claims": {
            name: metrics(eligible, name) for name in ("structured_label", "nli_label", "combined_label")
        },
        "latency_ms": {
            name: {
                "p50": float(np.percentile([r[name] for r in rows], 50)),
                "p95": float(np.percentile([r[name] for r in rows], 95)),
            }
            for name in ("structured_ms", "nli_ms")
        },
        "entity_resolution_abstentions": sum(
            "unresolved or ambiguous" in r["structured"]["reason"] for r in rows
        ),
        "entity_resolution_errors": None,
        "error_adjudication_note": "Resolution errors need source/entity inspection; abstentions are not counted as errors.",
        "mapping_errors": None,
        "disagreements": sum(r["disagreement"] for r in rows),
        "production_authority": "rules only; unchanged",
    }


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=30, choices=range(1, 31))
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--component", choices=("both", "structured", "nli"), default="both")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    spec_path = RESULTS_ROOT / "validation_cases.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    frozen = {
        "policy": POLICY_VERSION,
        "cases_sha256": hashlib.sha256(spec_path.read_bytes()).hexdigest(),
        "implementation_sha256": hashlib.sha256(
            (ROOT / "app/structured_verification.py").read_bytes()
        ).hexdigest(),
        "nli_thresholds": [0.60, 0.98, 0.30],
        "retrieval": "baseline",
        "cloudflare_pooling": "mean",
    }
    meta = OUTPUT / "run_metadata.json"
    if meta.exists() and json.loads(meta.read_text(encoding="utf-8")) != frozen:
        raise SystemExit("Frozen structured evaluation configuration changed; do not tune/reuse results")
    save(meta, frozen)
    transport_protocol = OUTPUT / "transport_protocol.json"
    if not transport_protocol.exists():
        save(
            transport_protocol,
            {
                "introduced_at": utc_now(),
                "scope": "benchmark transport only; frozen semantic implementation and cases unchanged",
                "concurrency": 1,
                "min_spacing_seconds": 1,
                "maxlag": 5,
                "max_retries_per_request": 3,
                "max_backoff_seconds_per_case": 180,
                "backoff": "max(Retry-After, 5 * 2**retry_index) + uniform(0,1) seconds",
                "transport_sha256": hashlib.sha256(
                    (ROOT / "benchmarks/structured_transport.py").read_bytes()
                ).hexdigest(),
            },
        )
    prediction_path = OUTPUT / "predictions.jsonl"
    if prediction_path.exists() and not args.resume:
        raise SystemExit("Existing results require --resume")
    rows = read_records(prediction_path)
    rows = latest_attempts(rows)
    completed_ids = {row["id"] for row in rows if component_completed(row, args.component)}
    session_id = str(uuid4())
    settings = Settings()
    if settings.aegis_embedding_provider != "cloudflare" or settings.cloudflare_embedding_pooling != "mean":
        raise SystemExit("Frozen NLI comparison requires the existing Cloudflare mean configuration")
    caches = [
        BenchmarkCache(ROOT / ".benchmark_data" / name)
        for name in ("structured_wikidata.sqlite", "structured_nli.sqlite")
    ]
    async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
        wd_transport = WikidataCacheTransport(
            client, settings, caches[0], journal=OUTPUT / "wikidata_events.jsonl"
        )
        provider = WikidataProvider(wd_transport)
        verifier = StructuredVerifier(provider)
        nli_transport = CachedTransport(client, settings, caches[1])
        experiment = LocalNLIExperiment(settings)
        pipeline = Pipeline(
            CachedModels(nli_transport, settings), WikipediaRetriever(nli_transport), settings
        )
        nli_runner = LocalNLILiveInspection(experiment, pipeline)
        before_memory = memory_bytes()
        try:
            for case in spec["cases"][: args.limit]:
                if case["id"] in completed_ids:
                    continue
                wd_transport.begin_case()
                previous = next((r for r in rows if r["id"] == case["id"]), None)
                parsed = parse_claim(case["claim"])
                if previous and structured_completed(previous):
                    structured = previous["structured"]
                elif args.component == "nli":
                    structured = (
                        previous["structured"]
                        if previous
                        else {
                            "status": "STRUCTURED_NOT_EVALUATED",
                            "reason": "Not requested in independent NLI component run",
                            "latency_ms": 0,
                        }
                    )
                else:
                    structured = await verifier.verify(case["claim"])
                subject = structured.get("subject")
                if subject and parsed and not structured.get("statement_retrieval"):
                    structured["statement_retrieval"] = wd_transport.statement_source(
                        subject["qid"], parsed.property_id
                    )
                start = perf_counter()
                if previous and nli_completed(previous):
                    nli = previous["nli"]
                    nli_origin = "saved_completed_component"
                elif args.component == "structured" or (
                    args.component == "both" and structured["status"] == "STRUCTURED_ERROR"
                ):
                    nli = {
                        "claims": [],
                        "provider_failures": ["comparison deferred after sustained Wikidata failure"],
                    }
                    nli_origin = "not_run"
                else:
                    try:
                        nli = await nli_runner.inspect_predefined_claim(case["claim"], case["id"], "baseline")
                    except ProviderError as exc:
                        nli = {"claims": [], "provider_failures": [f"{exc.provider}: {exc.code}"]}
                    nli_origin = "existing_baseline_with_exact_signal_cache"
                nli_ms = (perf_counter() - start) * 1000
                if nli_origin == "saved_completed_component":
                    nli_ms = nli.get("latency_ms", {}).get("total", previous["nli_ms"])
                nli_label = (
                    nli["claims"][0]["experimental_status"] if nli["claims"] else "INSUFFICIENT_EVIDENCE"
                )
                row = {
                    **case,
                    "eligible": parsed is not None and not parsed.uncertain,
                    "structured": structured,
                    "nli": nli,
                    "structured_label": structured["status"].removeprefix("STRUCTURED_")
                    if structured["status"] in {"STRUCTURED_SUPPORTED", "STRUCTURED_CONTRADICTED"}
                    else "INSUFFICIENT_EVIDENCE",
                    "nli_label": nli_label,
                    "combined_label": combined_status(structured, nli).removeprefix("EXPERIMENTAL_"),
                    "disagreement": disagreement(structured, nli),
                    "structured_ms": structured["latency_ms"],
                    "nli_ms": round(nli_ms, 2),
                    "nli_origin": nli_origin,
                    "evaluated_at": utc_now(),
                }
                row["session_id"] = session_id
                rows = [r for r in rows if r["id"] != case["id"]] + [row]
                append_record(prediction_path, row)
                save(OUTPUT / "summary.json", summarize(rows))
                save(
                    OUTPUT / "provider_accounting.json",
                    {
                        "wikidata": dict(wd_transport.counts),
                        "wikidata_memory_cache": dict(provider.counts),
                        "nli": dict(nli_transport.counts),
                        "memory_before": before_memory,
                        "memory_current": memory_bytes(),
                        "historical_request_accounting": "This invocation only; completed records are never reconstructed.",
                    },
                )
                append_record(
                    OUTPUT / "provider_accounting_history.jsonl",
                    {
                        "session_id": session_id,
                        "component": args.component,
                        "wikidata": dict(wd_transport.counts),
                        "nli": dict(nli_transport.counts),
                    },
                )
                print(
                    f"attempted={len(rows)}/30 completed={sum(completed(r) for r in rows)}/30 {case['id']} structured={row['structured_label']} nli={nli_label} combined={row['combined_label']}",
                    flush=True,
                )
                failures = nli_blocking_failures(nli)
                if (args.component != "nli" and structured["status"] == "STRUCTURED_ERROR") or (
                    args.component != "structured" and failures
                ):
                    print(
                        "Provider limit/error; progress preserved. Stop without automatic restarts.",
                        flush=True,
                    )
                    break
                if memory_bytes().get("peak_rss", 0) > 1024**3:
                    print("Memory target exceeded; progress preserved.", flush=True)
                    break
        finally:
            experiment.model.close()
            for cache in caches:
                cache.close()


if __name__ == "__main__":
    asyncio.run(main())
