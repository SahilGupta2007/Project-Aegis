from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

import httpx
import numpy as np

from app.config import Settings
from app.deterministic import check, strong_conflict
from app.evidence import passages
from app.providers import ProviderError, RemoteModels, Transport
from app.schemas import NLI, BinaryEntailment, Evidence
from app.text import overlap
from app.verifier import (
    BINARY_LEXICAL_COVERAGE,
    CONTRADICTION_THRESHOLD,
    EMBEDDING_RELEVANCE,
    ENTAILMENT_THRESHOLD,
    LEXICAL_RELEVANCE,
    verify_claim,
)
from benchmarks.cache import BenchmarkCache
from benchmarks.metrics import binary_scores, classification, deterministic_analysis, latency
from benchmarks.scifact import (
    LABELS,
    LICENSE,
    REVISION,
    SOURCE_REPOSITORY,
    class_counts,
    download,
    load,
    stratified_sample,
)


def milliseconds(start: float) -> float:
    return round((perf_counter() - start) * 1000, 3)


def candidates(record: Any, mode: str) -> list[Evidence]:
    if mode == "gold_evidence":
        texts = record.rationale_sentences
        return [
            Evidence(
                source_name="SciFact",
                title="Annotated rationale",
                snippet=text[:1200],
                retrieval_score=overlap(record.claim, text),
            )
            for text in texts
        ]
    found: list[Evidence] = []
    for document in record.documents:
        context = " ".join([str(document["title"]), *map(str, document["abstract"])])
        found.extend(
            Evidence(
                source_name="SciFact",
                title=str(document["title"])[:300],
                url=f"https://api.semanticscholar.org/CorpusID:{document['doc_id']}",
                snippet=text,
                retrieval_score=overlap(record.claim, text),
            )
            for text in passages(context, record.claim)
        )
    unique = {item.snippet.casefold(): item for item in found}
    return sorted(unique.values(), key=lambda item: item.retrieval_score, reverse=True)[:6]


class Evaluator:
    def __init__(self, models: RemoteModels, settings: Settings, cache: BenchmarkCache, mode: str) -> None:
        self.models, self.settings, self.cache, self.mode = models, settings, cache, mode
        self.stats: Counter[str] = Counter()
        self.quota_events: list[dict[str, Any]] = []

    def record_provider_error(self, record_id: str, stage: str, error: ProviderError) -> None:
        self.stats[f"provider_error:{error.code}"] += 1
        if error.code in {"http_402", "rate_limited"}:
            self.quota_events.append(
                {
                    "example_id": record_id,
                    "stage": stage,
                    "provider": error.provider,
                    "code": error.code,
                    "retry_after_seconds": error.retry_after_seconds,
                    "rate_limit_metadata": error.rate_limit_metadata,
                }
            )

    async def _embed(self, claim: str, evidence: list[Evidence]) -> float:
        if not evidence:
            return 0.0
        texts = list(dict.fromkeys([claim, *(item.snippet for item in evidence)]))
        key = self.cache.key(
            "embedding", self.settings.hf_embedding_model, self.mode, claim, "\n".join(texts[1:])
        )
        cached = self.cache.get(key)
        if cached is None:
            self.stats["embedding_requests"] += 1
            vectors = await self.models.embed(texts)
            cached = vectors.tolist()
            self.cache.put(key, "embedding", cached)
            self.stats["remote_embedding_calls"] += 1
        else:
            self.stats["embedding_cache_hits"] += 1
        vectors = np.asarray(cached, dtype=np.float32)
        for item, vector in zip(evidence, vectors[1:], strict=True):
            item.retrieval_score = float(np.clip(np.dot(vectors[0], vector), 0, 1))
            item.ranking_method = "embedding"
        return 0.0

    async def _verify(self, claim: str, item: Evidence) -> None:
        key = self.cache.key("verifier", self.settings.hf_nli_model, self.mode, claim, item.snippet)
        cached = self.cache.get(key)
        if cached is None:
            self.stats["verifier_requests"] += 1
            signal = await self.models.verify(item.snippet, claim)
            cached = signal.model_dump()
            self.cache.put(key, "verifier", cached)
            self.stats["remote_verifier_calls"] += 1
        else:
            self.stats["verifier_cache_hits"] += 1
        item.verification_mode = self.models.verification_mode
        if self.models.verification_mode == "three_way_nli":
            item.nli = NLI.model_validate(cached)
        else:
            item.evidence_support_score = BinaryEntailment.model_validate(cached).evidence_support_score

    async def evaluate(self, record: Any) -> dict:
        started = perf_counter()
        evidence = candidates(record, self.mode)
        provider_errors: list[str] = []
        phase = perf_counter()
        try:
            await self._embed(record.claim, evidence)
        except ProviderError as exc:
            provider_errors.append(str(exc))
            self.record_provider_error(record.example_id, "embedding", exc)
            if exc.code in {"http_402", "rate_limited"}:
                return {"example_id": record.example_id, "provider_errors": provider_errors}
        embedding_ms = milliseconds(phase)
        ranked = sorted(evidence, key=lambda item: item.retrieval_score, reverse=True)[
            : self.settings.max_evidence_per_claim
        ]
        phase = perf_counter()
        for item in ranked:
            try:
                await self._verify(record.claim, item)
            except ProviderError as result:
                item.verification_mode = self.models.verification_mode
                item.verifier_error = result.code
                provider_errors.append(str(result))
                self.record_provider_error(record.example_id, "verifier", result)
                if result.code in {"http_402", "rate_limited"}:
                    return {"example_id": record.example_id, "provider_errors": provider_errors}
        verifier_ms = milliseconds(phase)
        phase = perf_counter()
        for item in ranked:
            item.mismatches = check(record.claim, item.snippet)
            item.deterministic_conflict = strong_conflict(record.claim, item.snippet)
        verdict = verify_claim(0, record.claim, ranked, self.models.verification_mode)
        local_ms = milliseconds(phase)
        scores = [item.evidence_support_score for item in ranked if item.evidence_support_score is not None]
        signal_names = sorted(
            {name for item in ranked for name, value in item.mismatches.model_dump().items() if value}
        )
        return {
            "example_id": record.example_id,
            "claim": record.claim,
            "dataset_label": record.label,
            "gold_label": LABELS[record.label],
            "predicted_label": verdict.status,
            "selected_evidence": [item.model_dump(mode="json") for item in ranked],
            "evidence_support_score": max(scores) if scores else None,
            "retrieval_embedding_similarity": max((item.retrieval_score for item in ranked), default=None),
            "deterministic_signals": signal_names,
            "deterministic_conflict": any(item.deterministic_conflict for item in ranked),
            "decision_reasons": verdict.decision_reasons,
            "provider_errors": provider_errors,
            "latency_ms": {
                "embedding": embedding_ms,
                "verifier": verifier_ms,
                "local_decision": local_ms,
                "total": milliseconds(started),
            },
        }


def git_commit(root: Path) -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True, capture_output=True, check=False
    )
    return result.stdout.strip() if result.returncode == 0 else None


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Malformed resume file at line {line_number}") from exc
    return rows


def pending_records(selected: list[Any], existing: list[dict]) -> list[Any]:
    done = {row["example_id"] for row in existing}
    return [record for record in selected if record.example_id not in done]


def successful_rows(rows: list[dict]) -> list[dict]:
    return [row for row in rows if not row.get("provider_errors")]


def retryable_provider_errors(errors: list[str]) -> bool:
    transient = ("timeout", "http_502", "http_503", "rate_limited", "connection_failed")
    return bool(errors) and all(any(code in error for code in transient) for error in errors)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def error_group(row: dict) -> str | None:
    gold, predicted = row["gold_label"], row["predicted_label"]
    if gold == predicted:
        return None
    if predicted == "SUPPORTED":
        return "false_support" if gold == "CONTRADICTED" else "NOINFO_predicted_support"
    if predicted == "CONTRADICTED":
        return "false_contradiction"
    if gold == "SUPPORTED":
        return "support_predicted_insufficient"
    if gold == "CONTRADICTED":
        return "contradiction_predicted_insufficient"
    return "other"


def make_summary(
    args: argparse.Namespace, settings: Settings, original: dict, rows: list[dict], stats: Counter
) -> dict:
    errors = [dict(row, error_group=error_group(row)) for row in rows if error_group(row)]
    provider_errors = Counter(error for row in rows for error in row["provider_errors"])
    metadata = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": git_commit(Path(__file__).resolve().parents[2]),
        "dataset": "SciFact",
        "dataset_repository": SOURCE_REPOSITORY,
        "dataset_revision": REVISION,
        "license": LICENSE,
        "split": args.split,
        "mode": args.mode,
        "seed": args.seed,
        "requested_limit": args.limit,
        "original_class_counts": original,
        "sampled_class_counts": dict(Counter(row["dataset_label"] for row in rows)),
        "embedding_model": settings.hf_embedding_model,
        "verifier_model": settings.hf_nli_model,
        "verification_mode": settings.hf_nli_url and "three_way_nli" or "binary_entailment",
        "thresholds": {
            "support": ENTAILMENT_THRESHOLD,
            "contradiction": CONTRADICTION_THRESHOLD,
            "embedding_relevance": EMBEDDING_RELEVANCE,
            "lexical_relevance": LEXICAL_RELEVANCE,
            "binary_lexical_coverage": BINARY_LEXICAL_COVERAGE,
        },
    }
    return {
        "metadata": metadata,
        "execution": {
            "completed_examples": len(rows),
            "failed_examples": sum(bool(row["provider_errors"]) for row in rows),
            "provider_errors": dict(provider_errors),
            "rate_limits": sum("rate_limited" in error for error in provider_errors.elements()),
            **stats,
        },
        "classification": classification(rows),
        "binary_support_score": binary_scores(rows),
        "deterministic_signal_analysis": deterministic_analysis(rows),
        "latency_ms": latency(rows),
        "error_groups": dict(Counter(row["error_group"] for row in errors)),
    }


def markdown(summary: dict) -> str:
    meta, result = summary["metadata"], summary["classification"]
    lines = [
        "# SciFact baseline report",
        "",
        "## Dataset",
        "",
        f"Source: {meta['dataset_repository']}  ",
        f"Revision: {meta['dataset_revision']}  ",
        f"Split / mode: {meta['split']} / {meta['mode']}  ",
        f"License: {meta['license']}  ",
        f"Original counts: `{meta['original_class_counts']}`  ",
        f"Sampled counts: `{meta['sampled_class_counts']}`",
        "",
        "## Baseline configuration",
        "",
        f"Embedding: `{meta['embedding_model']}`; verifier: `{meta['verifier_model']}`; mode: `{meta['verification_mode']}`.  ",
        f"Production thresholds (unchanged): `{meta['thresholds']}`.",
        "",
        "## Main benchmark",
        "",
        f"Completed: {summary['execution']['completed_examples']}; provider-affected: {summary['execution']['failed_examples']}.  ",
        f"Accuracy: {result['accuracy']:.4f}; macro precision: {result['macro_precision']:.4f}; macro recall: {result['macro_recall']:.4f}; macro F1: {result['macro_f1']:.4f}.  ",
        f"False contradiction rate: {result['false_contradiction_rate']:.4f}; false support rate: {result['false_support_rate']:.4f}; contradiction recall: {result['contradiction_recall']:.4f}.",
        "",
        "| Class | Precision | Recall | F1 | Support |",
        "|---|---:|---:|---:|---:|",
    ]
    for label, values in result["per_class"].items():
        lines.append(
            f"| {label} | {values['precision']:.4f} | {values['recall']:.4f} | {values['f1']:.4f} | {values['support']} |"
        )
    lines.extend(
        [
            "",
            "Confusion matrix (rows=gold, columns=prediction):",
            "",
            "```json",
            json.dumps(result["confusion_matrix"], indent=2),
            "```",
            "",
            "## Binary support-score analysis",
            "",
            "These are discrimination metrics for an uncalibrated score, not calibration metrics.",
            "",
            "```json",
            json.dumps(summary["binary_support_score"], indent=2),
            "```",
            "",
            "## Deterministic-signal contribution",
            "",
            "```json",
            json.dumps(summary["deterministic_signal_analysis"], indent=2),
            "```",
            "",
            "## Latency and execution",
            "",
            "```json",
            json.dumps({"latency_ms": summary["latency_ms"], "execution": summary["execution"]}, indent=2),
            "```",
            "",
            "## Error analysis",
            "",
            f"Misclassification groups: `{summary['error_groups']}`. See `scifact_errors.jsonl` for inspectable records.",
            "",
            "## Limitations",
            "",
            "This is a bounded pilot on supplied SciFact evidence, not open-web retrieval or claim extraction. "
            "The BART endpoint emits binary evidence-support scores and cannot by itself distinguish contradiction from neutral. "
            "Gold-evidence mode excludes NOINFO claims because they have no annotated rationale. Scores are uncalibrated.",
            "",
            "## Recommended next experiment",
            "",
            "Evaluate a true three-way scientific NLI verifier on a separate development/tuning split, then test unchanged choices on a held-out split. Benchmark claim extraction separately.",
            "",
        ]
    )
    return "\n".join(lines)


async def run(args: argparse.Namespace) -> None:
    root = Path(__file__).resolve().parents[1]
    records = load(download(root / ".benchmark_data"), args.split)
    selected = stratified_sample(records, args.limit, args.seed, args.classes)
    if args.mode == "gold_evidence":
        selected = [record for record in selected if record.label != "NOINFO"]
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    predictions = output / "scifact_predictions.jsonl"
    # Resume only completed records; transient provider failures are retried and replaced.
    source = predictions if predictions.is_file() else (args.resume_from or predictions)
    existing = successful_rows(read_jsonl(source)) if args.resume else []
    selected_ids = {record.example_id for record in selected}
    if len({row["example_id"] for row in existing}) != len(existing) or any(
        row["example_id"] not in selected_ids for row in existing
    ):
        raise ValueError("Resume rows are not unique members of the selected SciFact sample")
    settings = Settings(max_concurrency=args.concurrency)
    cache = BenchmarkCache(root / ".benchmark_data" / "benchmark_cache.sqlite3")
    limits = httpx.Limits(max_connections=args.concurrency, max_keepalive_connections=args.concurrency)
    timeout = httpx.Timeout(settings.request_timeout_seconds)
    async with httpx.AsyncClient(limits=limits, timeout=timeout, follow_redirects=False) as client:
        evaluator = Evaluator(RemoteModels(Transport(client, settings), settings), settings, cache, args.mode)
        semaphore = asyncio.Semaphore(args.concurrency)

        async def bounded(record: Any) -> dict:
            async with semaphore:
                result = await evaluator.evaluate(record)
                for delay in (1, 2):
                    if not retryable_provider_errors(result["provider_errors"]) or any(
                        "rate_limited" in error for error in result["provider_errors"]
                    ):
                        break
                    await asyncio.sleep(delay)
                    result = await evaluator.evaluate(record)
                return result

        pending = pending_records(selected, existing)
        for start in range(0, len(pending), args.concurrency):
            batch = await asyncio.gather(
                *(bounded(record) for record in pending[start : start + args.concurrency])
            )
            existing.extend(successful_rows(batch))
            write_jsonl(predictions, existing)
            (output / "request_accounting.json").write_text(
                json.dumps(
                    {
                        "completed_records": len(existing),
                        "remaining_records": len(selected) - len(existing),
                        "current_run": dict(evaluator.stats),
                        "current_run_totals": {
                            "total_requests": evaluator.stats["embedding_requests"]
                            + evaluator.stats["verifier_requests"],
                            "cache_hits": evaluator.stats["embedding_cache_hits"]
                            + evaluator.stats["verifier_cache_hits"],
                            "provider_failures": sum(
                                count
                                for name, count in evaluator.stats.items()
                                if name.startswith("provider_error:")
                            ),
                            "rate_limit_responses": evaluator.stats["provider_error:rate_limited"],
                            "quota_payment_limit_responses": evaluator.stats["provider_error:http_402"],
                        },
                        "quota_events": evaluator.quota_events,
                        "historical_requests": "unknown; prior run did not persist exact request accounting",
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            if any(
                "http_402" in error or "rate_limited" in error
                for row in batch
                for error in row["provider_errors"]
            ):
                break
        summary = make_summary(args, settings, class_counts(records), existing, evaluator.stats)
    cache.close()
    (output / "scifact_baseline_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output / "scifact_baseline_report.md").write_text(markdown(summary), encoding="utf-8")
    errors = [dict(row, error_group=error_group(row)) for row in existing if error_group(row)]
    write_jsonl(output / "scifact_errors.jsonl", errors)
    print(json.dumps(summary, indent=2))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Aegis against the labeled SciFact verifier benchmark")
    parser.add_argument("--limit", type=int, default=150)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--classes", type=lambda value: tuple(value.split(",")), default=tuple(LABELS))
    parser.add_argument("--concurrency", type=int, choices=range(1, 5), default=3)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--resume-from", type=Path, help="Read existing clean rows without changing their file"
    )
    parser.add_argument("--output", type=Path, default=Path("benchmark_results/scifact_baseline"))
    parser.add_argument("--mode", choices=("gold_evidence", "full_context"), default="full_context")
    parser.add_argument("--split", choices=("train", "dev"), default="dev")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    return args


if __name__ == "__main__":
    asyncio.run(run(parse_args()))
