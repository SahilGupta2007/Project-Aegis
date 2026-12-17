"""Offline ONNX evaluation on frozen evidence. No inference API, generation, or retrieval."""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import asdict
from pathlib import Path

from app.local_nli import DEFAULT_MODEL_PATH, MANIFEST, LocalNLI, LocalNLIError, sha256
from benchmarks.local_nli import CLASSES, Policy, metrics, predictions, score, select_policy
from benchmarks.metrics import percentile
from scripts.run_fever_cross_domain import read_jsonl, write_json

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "benchmark_results" / "local_nli_experiment"
SOURCES = {
    "train": ROOT / "benchmark_results/scifact_final_verifier/train_signals/scifact_predictions.jsonl",
    "dev": ROOT / "benchmark_results/scifact_baseline/scifact_predictions.jsonl",
    "fever": ROOT / "benchmark_results/fever_cross_domain/predictions.jsonl",
}
PROTOCOL = {
    "version": "local-nli-experiment-v1",
    "selection_data": "809 SciFact training examples; saved supplied-evidence passages, no new retrieval",
    "cross_validation": "five official SciFact fold assignments restricted to training IDs; threshold selection on four folds, evaluation on fifth",
    "cost": "mean over gold classes of errors: false contradiction=4, false support=2, decisive-label abstention=1, correct=0",
    "tie_break": "macro F1, false contradiction rate, higher contradiction/entailment/relevance thresholds",
    "entailment_grid": [0.6, 0.7, 0.8, 0.9, 0.95],
    "contradiction_grid": [0.7, 0.8, 0.9, 0.95, 0.98],
    "lexical_relevance_grid": [0.0, 0.15, 0.3],
    "aggregation": "any qualifying support/contradiction from independent passages; competing signals abstain; no averaging",
    "raw_argmax": "any passage entailment/contradiction argmax; competing signals abstain; otherwise neutral",
    "relevance": "deterministic claim-token overlap only; no assumption of HF/Cloudflare score equivalence",
    "overlength": "256 total pair tokens, no truncation; unusable pair recorded as error; no example dropped",
    "dev": "previously inspected 150 cases, descriptive development comparison only",
    "fever": "same frozen 300 IDs; primary 200 gold-evidence claims, NEI absence handled separately; no threshold tuning",
    "scores": "uncalibrated normalized logits",
    "production_authority": "unchanged historical rules; experiment has no production authority",
}


def frozen_json(path: Path, value: dict) -> None:
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != value:
            raise ValueError(f"Frozen experiment metadata differs: {path.name}")
    else:
        write_json(path, value)


def validate_source(partition: str, rows: list[dict]) -> None:
    if len(rows) != {"train": 809, "dev": 150, "fever": 300}[partition]:
        raise ValueError("Source count differs from frozen experiment")
    if len({row["example_id"] for row in rows}) != len(rows) or any(
        row.get("provider_errors") for row in rows
    ):
        raise ValueError("Source contains duplicate IDs or provider failures")
    if partition == "fever":
        sample = json.loads((SOURCES[partition].parent / "sample.json").read_text(encoding="utf-8"))
        if set(sample["example_ids"]) != {row["example_id"] for row in rows}:
            raise ValueError("FEVER sample mismatch")
        if any(row["selected_evidence"] for row in rows if row["gold_label"] == "INSUFFICIENT_EVIDENCE"):
            raise ValueError("NEI unexpectedly contains gold evidence")


def collect(partition: str, model: LocalNLI, limit: int | None = None) -> list[dict]:
    sources = read_jsonl(SOURCES[partition])
    validate_source(partition, sources)
    frozen_json(
        OUTPUT / f"{partition}_metadata.json",
        {
            "source_sha256": sha256(SOURCES[partition]),
            "model": MANIFEST,
            "max_length": model.max_length,
            "threads": model.threads,
        },
    )
    path = OUTPUT / f"{partition}_predictions.jsonl"
    rows = read_jsonl(path)
    ids = [row["example_id"] for row in rows]
    if len(set(ids)) != len(ids) or set(ids) - {row["example_id"] for row in sources}:
        raise ValueError("Invalid resume IDs")
    complete = set(ids)
    for source in sources[:limit]:
        if source["example_id"] in complete:
            continue
        evidence = []
        for original in source["selected_evidence"]:
            item = {key: original.get(key) for key in ("snippet", "title", "url", "independent")}
            item["independent"] = original.get("independent", True)
            try:
                item["local_nli"] = model.predict([(original["snippet"], source["claim"])])[0]
            except LocalNLIError as exc:
                if str(exc) in {
                    "memory_limit_exceeded",
                    "memory_pressure",
                    "model_load_failed",
                    "model_missing",
                }:
                    raise
                item["error"] = str(exc)
            evidence.append(item)
        row = {
            "example_id": source["example_id"],
            "claim": source["claim"],
            "gold_label": source["gold_label"],
            "evidence": evidence,
        }
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        rows.append(row)
        if len(rows) % 25 == 0:
            print(f"{partition}: {len(rows)}/{len(sources)}", flush=True)
    return rows


def training(rows: list[dict]) -> dict:
    from scripts.run_learned_verifier import fold_assignments

    assignments = fold_assignments()
    folds, held_out = [], []
    for fold in range(1, 6):
        train = [row for row in rows if assignments[row["example_id"]] != fold]
        test = [row for row in rows if assignments[row["example_id"]] == fold]
        policy, _ = select_policy(train)
        folds.append(
            {
                "fold": fold,
                "policy": asdict(policy),
                "raw": metrics(test, None),
                "policy_metrics": metrics(test, policy),
            }
        )
        held_out.extend(predictions(test, policy))
    policy, tradeoff = select_policy(rows)
    frozen_json(
        OUTPUT / "frozen_policy.json",
        {
            "protocol": PROTOCOL,
            "policy": asdict(policy),
            "selection_source_sha256": sha256(OUTPUT / "train_predictions.jsonl"),
        },
    )
    write_json(OUTPUT / "threshold_tradeoff.json", {"tradeoff": tradeoff})
    return {
        "raw": metrics(rows, None),
        "nested_policy_cv": score(held_out, CLASSES),
        "selected_on_all_training": {"policy": asdict(policy), "metrics": metrics(rows, policy)},
        "folds": folds,
        "fold_mean_std": {
            kind: {
                key: {
                    "mean": statistics.fmean(f[kind][key] for f in folds),
                    "std": statistics.pstdev(f[kind][key] for f in folds),
                }
                for key in (
                    "accuracy",
                    "macro_f1",
                    "false_contradiction_rate",
                    "false_support_rate",
                    "abstention_rate",
                )
            }
            for kind in ("raw", "policy_metrics")
        },
    }


def describe(rows: list[dict], policy: Policy, labels: tuple[str, ...] = CLASSES) -> dict:
    timings = [e["local_nli"]["inference_ms"] for row in rows for e in row["evidence"] if e.get("local_nli")]
    return {
        "examples": len(rows),
        "raw": metrics(rows, None, labels),
        "policy": metrics(rows, policy, labels),
        "pairs": sum(len(row["evidence"]) for row in rows),
        "pair_errors": sum(bool(e.get("error")) for row in rows for e in row["evidence"]),
        "inference_ms": {
            "p50": percentile(timings, 0.5),
            "p90": percentile(timings, 0.9),
            "p95": percentile(timings, 0.95),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("train", "evaluate", "smoke"), required=True)
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    frozen_json(OUTPUT / "protocol.json", PROTOCOL)
    model = LocalNLI(DEFAULT_MODEL_PATH)
    try:
        if args.stage in {"train", "smoke"}:
            rows = collect("train", model, 20 if args.stage == "smoke" else None)
            if args.stage == "train":
                write_json(OUTPUT / "scifact_training_summary.json", training(rows))
                print("Policy frozen. FEVER has not been evaluated by this command.", flush=True)
        else:
            frozen = json.loads((OUTPUT / "frozen_policy.json").read_text(encoding="utf-8"))
            if frozen["protocol"] != PROTOCOL or frozen["selection_source_sha256"] != sha256(
                OUTPUT / "train_predictions.jsonl"
            ):
                raise ValueError("Frozen policy provenance mismatch")
            policy = Policy(**frozen["policy"])
            dev = collect("dev", model)
            write_json(OUTPUT / "scifact_dev_summary.json", describe(dev, policy))
            fever = collect("fever", model)
            gold = [row for row in fever if row["gold_label"] != "INSUFFICIENT_EVIDENCE"]
            write_json(OUTPUT / "fever_a_summary.json", describe(gold, policy, CLASSES[:2]))
            write_json(OUTPUT / "fever_b_summary.json", describe(fever, policy))
            print("Completed locked FEVER and descriptive SciFact dev evaluation.", flush=True)
    finally:
        model.close()


if __name__ == "__main__":
    main()
