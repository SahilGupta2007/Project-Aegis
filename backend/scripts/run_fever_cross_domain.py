"""Evaluate the unchanged SciFact Model A on official FEVER gold evidence."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import statistics
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

import httpx

from app.config import Settings
from app.deterministic import check, strong_conflict
from app.providers import ProviderError, RemoteModels, Transport
from app.schemas import Evidence
from app.shadow import ShadowVerifier
from app.verifier import verify_claim
from benchmarks.cache import BenchmarkCache
from benchmarks.fever import (
    CLAIMS_MD5,
    LABELS,
    WIKI_MD5,
    FeverRecord,
    counts,
    load_claims,
    resolve_evidence,
    sample,
)
from benchmarks.learned import FEATURE_NAMES, extract_features
from benchmarks.metrics import percentile
from benchmarks.metrics import summary as distribution
from benchmarks.runner import Evaluator

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".benchmark_data" / "fever"
OUTPUT = ROOT / "benchmark_results" / "fever_cross_domain"
CLASSES = tuple(LABELS.values())
SIGNALS = (
    "claim_character_count",
    "claim_token_count",
    "evidence_character_count",
    "evidence_token_count",
    "claim_numeric_count",
    "evidence_numeric_count",
    "lexical_max",
    "embedding_max",
    "support_max",
)


def md5(path: Path) -> str:
    digest = hashlib.md5()  # noqa: S324 - published dataset integrity checksum, not security
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def append_jsonl(path: Path, row: dict) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def chosen_rows(records: list[FeverRecord], smoke: bool) -> list[FeverRecord]:
    if not smoke:
        return records
    picked = Counter()
    result = []
    for record in records:
        if picked[record.label] < 10:
            result.append(record)
            picked[record.label] += 1
    return result


def fixed_sample(records: list[FeverRecord], output: Path) -> list[FeverRecord]:
    selected = sample(records, 100, 42)
    spec = {
        "source": "official FEVER 2018 shared_task_dev.jsonl",
        "seed": 42,
        "per_class": 100,
        "claim_file_md5": CLAIMS_MD5,
        "wiki_archive_md5": WIKI_MD5,
        "example_ids": [record.example_id for record in selected],
        "evidence_policy": "shortest complete annotated evidence set; ties use released order",
    }
    path = output / "sample.json"
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != spec:
            raise ValueError("Frozen FEVER sample metadata differs from the selected source")
    else:
        write_json(path, spec)
    return selected


def evidence_map(selected: list[FeverRecord]) -> dict[tuple[str, int], str]:
    path = DATA / "selected_evidence.json"
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        found = {(page, int(sentence)): text for page, sentence, text in saved["sentences"]}
        needed = {ref for record in selected for ref in record.evidence}
        if saved.get("wiki_archive_md5") == WIKI_MD5 and set(found) == needed:
            return found
    found = resolve_evidence(DATA / "wiki-pages.zip", selected)
    write_json(
        path,
        {"wiki_archive_md5": WIKI_MD5, "sentences": [[*key, text] for key, text in sorted(found.items())]},
    )
    return found


def score(rows: list[dict], labels: tuple[str, ...]) -> dict:
    """Macro averages cover the gold classes; abstentions remain a third prediction column."""
    matrix = {gold: {prediction: 0 for prediction in CLASSES} for gold in labels}
    for row in rows:
        matrix[row["gold_label"]][row["predicted_label"]] += 1
    per_class = {}
    for label in labels:
        tp = matrix[label][label]
        fp = sum(matrix[other][label] for other in labels if other != label)
        fn = sum(matrix[label][other] for other in CLASSES if other != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "support": sum(matrix[label].values()),
        }
    total = len(rows)
    non_contradicted = [row for row in rows if row["gold_label"] != "CONTRADICTED"]
    non_supported = [row for row in rows if row["gold_label"] != "SUPPORTED"]
    return {
        "count": total,
        "accuracy": sum(matrix[label][label] for label in labels) / total if total else None,
        "macro_precision": statistics.fmean(item["precision"] for item in per_class.values()),
        "macro_recall": statistics.fmean(item["recall"] for item in per_class.values()),
        "macro_f1": statistics.fmean(item["f1"] for item in per_class.values()),
        "per_class": per_class,
        "confusion_matrix": matrix,
        "false_contradiction_rate": sum(row["predicted_label"] == "CONTRADICTED" for row in non_contradicted)
        / len(non_contradicted)
        if non_contradicted
        else None,
        "false_support_rate": sum(row["predicted_label"] == "SUPPORTED" for row in non_supported)
        / len(non_supported)
        if non_supported
        else None,
        "abstention_rate": sum(row["predicted_label"] == "INSUFFICIENT_EVIDENCE" for row in rows) / total
        if total
        else None,
        "gold_evidence_abstention_rate": sum(
            row["predicted_label"] == "INSUFFICIENT_EVIDENCE"
            for row in rows
            if row["gold_label"] != "INSUFFICIENT_EVIDENCE"
        )
        / max(1, sum(row["gold_label"] != "INSUFFICIENT_EVIDENCE" for row in rows)),
    }


def latency(rows: list[dict]) -> dict:
    return {
        key: {
            "p50": percentile(values, 0.5),
            "p90": percentile(values, 0.9),
            "p95": percentile(values, 0.95),
            "count": len(values),
        }
        for key in ("embedding", "bart", "feature", "model", "total")
        if (values := [row["latency_ms"][key] for row in rows if row["latency_ms"].get(key) is not None])
    }


def feature_shift(rows: list[dict]) -> dict:
    scifact = read_jsonl(
        ROOT / "benchmark_results" / "scifact_final_verifier" / "train_signals" / "scifact_predictions.jsonl"
    )
    source = [extract_features(row) for row in scifact if not row.get("provider_errors")]
    target = [row["features"] for row in rows if row.get("features")]
    return {
        "scifact_training_count": len(source),
        "fever_gold_evidence_count": len(target),
        "features": {
            name: {
                "scifact": distribution(item[name] for item in source),
                "fever": distribution(item[name] for item in target),
            }
            for name in SIGNALS
        },
    }


def error_group(row: dict) -> str | None:
    gold, predicted = row["gold_label"], row["predicted_label"]
    if gold == predicted:
        return None
    if gold == "CONTRADICTED" and predicted == "INSUFFICIENT_EVIDENCE":
        return "missed_contradiction_abstained"
    if gold == "SUPPORTED" and predicted == "INSUFFICIENT_EVIDENCE":
        return "support_abstained"
    if predicted == "CONTRADICTED":
        return "false_contradiction"
    if predicted == "SUPPORTED":
        return "false_support"
    return "other"


def suspected_categories(row: dict) -> list[str]:
    # Diagnostics from frozen deterministic flags only; these are not semantic annotations.
    flags = {name for item in row["selected_evidence"] for name, value in item["mismatches"].items() if value}
    found = []
    if flags & {"numeric_mismatch", "year_mismatch", "date_mismatch", "integer_mismatch", "decimal_mismatch"}:
        found.append("possible_date_or_number_difference")
    if "negation_mismatch" in flags:
        found.append("possible_negation_difference")
    if "entity_mismatch" in flags:
        found.append("possible_entity_difference")
    if len(row["selected_evidence"]) > 1:
        found.append("multiple_gold_evidence_sentences")
    return found or ["unclassified_without_manual_review"]


def reports(rows: list[dict], accounting: dict, selected: list[FeverRecord], original_counts: dict) -> None:
    complete = len(rows) == len(selected)
    a_rows = [row for row in rows if row["dataset_label"] != "NOT ENOUGH INFO"]
    a = score(a_rows, CLASSES[:2]) if complete else None
    b = score(rows, CLASSES) if complete else None
    rule_a = (
        score([{**row, "predicted_label": row["rule_status"]} for row in a_rows], CLASSES[:2])
        if complete
        else None
    )
    rule_b = (
        score([{**row, "predicted_label": row["rule_status"]} for row in rows], CLASSES) if complete else None
    )
    common = {
        "dataset": "FEVER 2018 official labeled shared-task development split",
        "source": "https://fever.ai/dataset/fever.html",
        "license": "Wikipedia article terms or CC BY-SA 3.0 fallback; see https://fever.ai/download/fever/license.html",
        "split_size": sum(original_counts.values()),
        "split_class_counts": original_counts,
        "selected_class_counts": counts(selected),
        "completed_class_counts": dict(Counter(row["dataset_label"] for row in rows)),
        "complete": complete,
        "sample_size": len(selected),
        "model_changed": False,
        "model_threshold": 0.70,
        "score_is_calibrated": False,
    }
    a_summary = {
        **common,
        "method": "Gold FEVER evidence; SUPPORTS/REFUTES only; Model A may abstain",
        "metrics": a,
        "rule_metrics": rule_a,
        "latency_ms": latency(a_rows),
    }
    b_summary = {
        **common,
        "method": "Gold evidence for SUPPORTS/REFUTES; absence policy for NEI; no retrieval evaluation",
        "metrics": b,
        "rule_metrics": rule_b,
        "nei_model_inference_count": 0,
        "nei_absence_policy_count": sum(row["dataset_label"] == "NOT ENOUGH INFO" for row in rows),
        "latency_ms": latency(rows),
    }
    write_json(OUTPUT / "evaluation_a_summary.json", a_summary)
    write_json(OUTPUT / "evaluation_b_summary.json", b_summary)
    for name, report in (("a", a_summary), ("b", b_summary)):
        (OUTPUT / f"evaluation_{name}_report.md").write_text(
            f"# FEVER evaluation {name.upper()}\n\n"
            f"Completed: {len(rows)}/{len(selected)}. Full-sample metrics: {'available' if complete else 'not available; partial results are descriptive only'}.\n\n"
            f"Method: {report['method']}.\n\n"
            "Macro metrics for A average SUPPORTS and REFUTES only, with abstentions counted as errors. "
            "B includes NEI resolved by explicit absence policy, so its aggregate cannot measure retrieval or three-class model transfer.\n\n"
            f"```json\n{json.dumps(report['metrics'] if complete else None, indent=2)}\n```\n\n"
            f"Provider accounting: `{accounting}`. Model scores are uncalibrated.\n",
            encoding="utf-8",
        )
    errors = [
        {**row, "error_group": group, "suspected_categories": suspected_categories(row)}
        for row in rows
        if (group := error_group(row))
    ]
    (OUTPUT / "errors.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in errors), encoding="utf-8"
    )
    write_json(OUTPUT / "feature_shift.json", feature_shift(a_rows))
    observed_groups = {
        group: group_rows
        for group in sorted({error_group(row) or "correct" for row in a_rows})
        if (group_rows := [row for row in a_rows if (error_group(row) or "correct") == group])
    }
    write_json(
        OUTPUT / "failure_patterns.json",
        {
            "scope": "descriptive feature associations; no causal or manual category claims",
            "groups": {
                group: {
                    "count": len(group_rows),
                    "mean_features": {
                        name: statistics.fmean(row["features"][name] for row in group_rows)
                        for name in (
                            *SIGNALS,
                            "numeric_mismatch",
                            "negation_mismatch",
                            "strict_contradiction",
                        )
                    },
                    "raw_contradiction_abstentions": sum(row.get("abstained", False) for row in group_rows),
                }
                for group, group_rows in observed_groups.items()
            },
            "frozen_coefficient_source": "../scifact_final_verifier/feature_importance.json",
        },
    )
    groups = {
        group: [row for row in errors if row["error_group"] == group]
        for group in sorted({row["error_group"] for row in errors})
    }
    chosen = [
        row for group in groups.values() for row in sorted(group, key=lambda item: item["example_id"])[:8]
    ]
    (OUTPUT / "error_analysis_sample.md").write_text(
        "# Deterministic FEVER error review sample\n\nCategories below are heuristic signals, not human labels.\n\n"
        + "\n".join(
            f"## {row['example_id']} · {row['error_group']}\n\nClaim: {row['claim']}\n\nGold: {row['gold_label']}; Model A: {row['predicted_label']}; rules: {row['rule_status']}\n\nEvidence: "
            + " | ".join(item["snippet"] for item in row["selected_evidence"])
            + f"\n\nSuspected: {', '.join(row['suspected_categories'])}. Manual category: ______\n"
            for row in chosen
        ),
        encoding="utf-8",
    )


async def run(smoke: bool) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    claims_file, archive = DATA / "shared_task_dev.jsonl", DATA / "wiki-pages.zip"
    for path, expected in ((claims_file, CLAIMS_MD5), (archive, WIKI_MD5)):
        if not path.exists() or md5(path) != expected:
            raise ValueError(f"Missing or changed official FEVER file: {path}")
    records = load_claims(claims_file)
    selected = fixed_sample(records, OUTPUT)
    resolved = evidence_map(selected)
    existing = read_jsonl(OUTPUT / "predictions.jsonl")
    selected_ids = {row.example_id for row in selected}
    done = {row["example_id"] for row in existing}
    if len(done) != len(existing) or not done <= selected_ids:
        raise ValueError("Resume rows are duplicated or outside the frozen FEVER sample")
    settings = Settings(
        max_concurrency=1,
        request_timeout_seconds=60,
        aegis_learned_verifier_mode="shadow",
    )
    if (
        settings.hf_embedding_model,
        settings.hf_nli_model,
        settings.hf_embedding_dimension,
        settings.hf_embedding_url,
        settings.hf_nli_url,
    ) != ("BAAI/bge-small-en-v1.5", "facebook/bart-large-mnli", 384, "", ""):
        raise ValueError("Provider settings differ from frozen Model A signal configuration")
    shadow = ShadowVerifier(settings)
    if shadow.status != "ready" or tuple(shadow.feature_names) != FEATURE_NAMES:
        raise ValueError(f"Frozen Model A unavailable: {shadow.error_code}")
    accounting_path = OUTPUT / "provider_accounting.json"
    accounting = (
        json.loads(accounting_path.read_text(encoding="utf-8"))
        if accounting_path.exists()
        else {
            "embedding_requests": 0,
            "verifier_requests": 0,
            "embedding_cache_hits": 0,
            "verifier_cache_hits": 0,
            "429s": 0,
            "402s": 0,
            "provider_failures": 0,
            "retry_requests": 0,
            "rate_limit_wait_seconds": 0.0,
            "events": [],
        }
    )
    cache = BenchmarkCache(DATA / "fever_cache.sqlite3")
    last_request = 0.0
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(settings.request_timeout_seconds), follow_redirects=False
    ) as client:
        evaluator = Evaluator(
            RemoteModels(Transport(client, settings), settings), settings, cache, "binary_entailment"
        )

        async def remote(kind: str, claim: str, evidence: list[Evidence] | Evidence) -> None:
            nonlocal last_request
            # ponytail: one local paced worker; add shared rate state only if parallelism is ever needed.
            waited = 0.0
            for attempt in range(3):
                delay = max(0.0, 1.0 - (perf_counter() - last_request))
                if delay:
                    await asyncio.sleep(delay)
                key = "embedding_requests" if kind == "embedding" else "verifier_requests"
                before = evaluator.stats[key]
                try:
                    if kind == "embedding":
                        await evaluator._embed(claim, evidence)
                    else:
                        await evaluator._verify(claim, evidence)
                    if evaluator.stats[key] == before:
                        accounting[f"{kind}_cache_hits"] += 1
                    else:
                        accounting[key] += 1
                    return
                except ProviderError as error:
                    accounting[key] += int(evaluator.stats[key] > before)
                    accounting["provider_failures"] += 1
                    accounting["429s"] += int(error.code == "rate_limited")
                    accounting["402s"] += int(error.code == "http_402")
                    accounting["events"].append(
                        {
                            "stage": kind,
                            "code": error.code,
                            "retry_after_seconds": error.retry_after_seconds,
                            "headers": error.rate_limit_metadata,
                        }
                    )
                    if attempt == 2:
                        raise
                    if error.code == "rate_limited":
                        delay = error.retry_after_seconds if error.retry_after_seconds is not None else 5.0
                        if delay < 0 or delay + waited > 180:
                            raise
                        accounting["rate_limit_wait_seconds"] += delay
                    elif error.code in {"timeout", "connection_failed", "http_502", "http_503"}:
                        delay = 2.0 * (attempt + 1)
                        accounting["transient_retry_wait_seconds"] = (
                            accounting.get("transient_retry_wait_seconds", 0.0) + delay
                        )
                    else:
                        raise
                    accounting["retry_requests"] += 1
                    write_json(accounting_path, accounting)
                    await asyncio.sleep(delay)
                    waited += delay
                finally:
                    last_request = perf_counter()
                    write_json(accounting_path, accounting)

        for record in chosen_rows(selected, smoke):
            if record.example_id in done:
                continue
            started = perf_counter()
            evidence = [
                Evidence(
                    source_name="FEVER 2017 Wikipedia snapshot",
                    title=page,
                    snippet=resolved[(page, sentence)][:1200],
                )
                for page, sentence in record.evidence
            ]
            if record.label == "NOT ENOUGH INFO":
                row = {
                    "example_id": record.example_id,
                    "claim": record.claim,
                    "dataset_label": record.label,
                    "gold_label": LABELS[record.label],
                    "predicted_label": "INSUFFICIENT_EVIDENCE",
                    "prediction_source": "absence_policy_no_model_inference",
                    "rule_status": verify_claim(0, record.claim, [], "binary_entailment").status,
                    "selected_evidence": [],
                    "features": None,
                    "latency_ms": {
                        "embedding": None,
                        "bart": None,
                        "feature": None,
                        "model": None,
                        "total": (perf_counter() - started) * 1000,
                    },
                }
            else:
                try:
                    phase = perf_counter()
                    await remote("embedding", record.claim, evidence)
                    embedding_ms = (perf_counter() - phase) * 1000
                    # Keep one complete annotated set; production selects up to three passages.
                    ranked = sorted(evidence, key=lambda item: item.retrieval_score, reverse=True)[
                        : settings.max_evidence_per_claim
                    ]
                    phase = perf_counter()
                    for item in ranked:
                        await remote("verifier", record.claim, item)
                    bart_ms = (perf_counter() - phase) * 1000
                except ProviderError as error:
                    write_json(
                        OUTPUT / "last_provider_stop.json",
                        {
                            "example_id": record.example_id,
                            "provider": error.provider,
                            "code": error.code,
                            "retry_after_seconds": error.retry_after_seconds,
                            "rate_limit_metadata": error.rate_limit_metadata,
                            "completed": len(done),
                        },
                    )
                    print(f"Stopped at {len(done)}/300: {error.provider} {error.code}; saved progress")
                    break
                phase = perf_counter()
                for item in ranked:
                    item.mismatches = check(record.claim, item.snippet)
                    item.deterministic_conflict = strong_conflict(record.claim, item.snippet)
                rule = verify_claim(0, record.claim, ranked, "binary_entailment")
                features = extract_features(
                    {
                        "claim": record.claim,
                        "selected_evidence": [item.model_dump(mode="json") for item in ranked],
                        "deterministic_conflict": any(item.deterministic_conflict for item in ranked),
                    }
                )
                feature_ms = (perf_counter() - phase) * 1000
                observed = shadow.observe(record.claim, rule.status, ranked, "binary_entailment")
                if observed is None or observed.status is None:
                    raise ValueError(
                        f"Frozen Model A could not evaluate FEVER {record.example_id}: {observed.error_code if observed else 'disabled'}"
                    )
                row = {
                    "example_id": record.example_id,
                    "claim": record.claim,
                    "dataset_label": record.label,
                    "gold_label": LABELS[record.label],
                    "predicted_label": observed.status,
                    "raw_class": observed.raw_class,
                    "contradiction_score_uncalibrated": observed.contradiction_score,
                    "abstained": observed.abstained,
                    "prediction_source": "frozen_model_a",
                    "rule_status": rule.status,
                    "gold_evidence_set_count": record.evidence_set_count,
                    "gold_evidence_references": record.evidence,
                    "evidence_truncated_by_production_limit": len(evidence) > len(ranked),
                    "selected_evidence": [item.model_dump(mode="json") for item in ranked],
                    "features": features,
                    "latency_ms": {
                        "embedding": embedding_ms,
                        "bart": bart_ms,
                        "feature": feature_ms,
                        "model": observed.inference_latency_ms,
                        "total": (perf_counter() - started) * 1000,
                    },
                }
            append_jsonl(OUTPUT / "predictions.jsonl", row)
            done.add(record.example_id)
            accounting.update(
                completed_examples=len(done),
                remaining_examples=len(selected) - len(done),
                last_updated_utc=datetime.now(timezone.utc).isoformat(),
            )
            write_json(accounting_path, accounting)
            if len(done) % 10 == 0:
                print(f"FEVER progress: {len(done)}/300", flush=True)
    cache.close()
    rows = read_jsonl(OUTPUT / "predictions.jsonl")
    reports(rows, accounting, selected, counts(records))
    print(
        f"FEVER completed: {len(rows)}/300; A gold-evidence records: {sum(row['dataset_label'] != 'NOT ENOUGH INFO' for row in rows)}/200"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true", help="First ten selected records per FEVER class")
    asyncio.run(run(parser.parse_args().smoke))
