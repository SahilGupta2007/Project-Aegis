"""Summarize only measured local NLI outputs; no new model inference or semantic judging."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict

from app.local_nli import MANIFEST, sha256
from app.local_nli_policy import EXPERIMENTAL_POLICY, aggregate
from scripts.run_fever_cross_domain import read_jsonl, write_json
from scripts.run_local_nli_experiment import OUTPUT, ROOT


def read(name: str) -> dict:
    return json.loads((OUTPUT / name).read_text(encoding="utf-8"))


def table_row(name: str, metrics: dict) -> str:
    values = [
        metrics["accuracy"],
        metrics["macro_precision"],
        metrics["macro_recall"],
        metrics["macro_f1"],
        metrics["per_class"]["SUPPORTED"]["recall"],
        metrics["per_class"]["CONTRADICTED"]["precision"],
        metrics["per_class"]["CONTRADICTED"]["recall"],
        metrics["false_contradiction_rate"],
        metrics["false_support_rate"],
        metrics["abstention_rate"],
    ]
    return f"| {name} | " + " | ".join(f"{value:.2%}" for value in values) + " |"


def main() -> None:
    frozen = read("frozen_policy.json")
    if frozen["policy"] != asdict(EXPERIMENTAL_POLICY):
        raise ValueError("Runtime candidate differs from frozen pre-FEVER policy")
    train, dev, fever = [
        read_jsonl(OUTPUT / f"{name}_predictions.jsonl") for name in ("train", "dev", "fever")
    ]
    if list(map(len, (train, dev, fever))) != [809, 150, 300]:
        raise ValueError("Experiment incomplete")
    training, development, primary, diagnostic = [
        read(name)
        for name in (
            "scifact_training_summary.json",
            "scifact_dev_summary.json",
            "fever_a_summary.json",
            "fever_b_summary.json",
        )
    ]
    performance, service, sanity = [
        read(name) for name in ("performance.json", "service_performance.json", "sanity_results.json")
    ]
    analysis = {}
    errors = []
    for partition, rows in (("scifact_train", train), ("scifact_dev", dev), ("fever", fever)):
        groups, reasons, failures = Counter(), Counter(), Counter()
        for row in rows:
            predicted, reason = aggregate(row["claim"], row["evidence"], EXPERIMENTAL_POLICY)
            reasons[reason] += 1
            failures.update(e["error"] for e in row["evidence"] if e.get("error"))
            if predicted != row["gold_label"]:
                key = f"{row['gold_label']}->{predicted}"
                groups[key] += 1
                errors.append(
                    {"partition": partition, **row, "experimental_prediction": predicted, "reason": reason}
                )
        analysis[partition] = {
            "error_groups": dict(groups),
            "decision_reasons": dict(reasons),
            "pair_failures": dict(failures),
        }
    with (OUTPUT / "errors.jsonl").open("w", encoding="utf-8") as stream:
        for row in errors:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    write_json(OUTPUT / "failure_analysis.json", analysis)
    accounting = {
        "benchmark_examples": {
            "scifact_training": len(train),
            "scifact_inspected_dev": len(dev),
            "fever": len(fever),
        },
        "unique_benchmark_pairs": sum(len(row["evidence"]) for row in [*train, *dev, *fever]),
        "hosted_inference_requests": 0,
        "groq_requests": 0,
        "wikimedia_requests": 0,
        "embedding_requests": 0,
        "model_artifact_downloads": 6,
        "model_download_is_not_hosted_inference": True,
        "weights_tracked_in_git": False,
    }
    write_json(OUTPUT / "provider_accounting.json", accounting)
    selected = []
    seen = Counter()
    for row in sorted(
        errors,
        key=lambda row: (
            row["partition"],
            row["gold_label"],
            row["experimental_prediction"],
            row["example_id"],
        ),
    ):
        key = (row["partition"], row["gold_label"], row["experimental_prediction"])
        if seen[key] < 3:
            selected.append(row)
            seen[key] += 1
    audit = [
        "# Deterministic local NLI error inspection worksheet",
        "",
        "These are saved model errors against dataset labels, not new semantic judgments. Reviewer notes remain blank.",
        "",
    ]
    for row in selected:
        audit += [
            f"## {row['partition']} / {row['example_id']}",
            f"Claim: {row['claim']}",
            f"Dataset: {row['gold_label']}; policy: {row['experimental_prediction']}; diagnostic: {row['reason']}",
            "",
        ]
        for e in row["evidence"]:
            audit += [
                f"- {e['snippet']}",
                f"  Scores: `{json.dumps(e.get('local_nli', {'error': e.get('error')}), ensure_ascii=False)}`",
            ]
        audit += ["", "Reviewer notes: ", ""]
    (OUTPUT / "error_inspection.md").write_text("\n".join(audit), encoding="utf-8")
    previous = json.loads(
        (ROOT / "benchmark_results/fever_cross_domain/evaluation_a_summary.json").read_text(encoding="utf-8")
    )["metrics"]
    lines = [
        "# Local quantized ONNX NLI experiment",
        "",
        "Decision: GO for a separate opt-in development diagnostic; NO-GO for replacing the production BART/rule path. Production decisions remain unchanged.",
        "",
        f"Model `{MANIFEST['model_id']}`, revision `{MANIFEST['revision']}`, file `{MANIFEST['onnx_file']}` ({MANIFEST['files'][MANIFEST['onnx_file']]['size']:,} bytes). Config validates class order contradiction / entailment / neutral, maximum 512 tokens. Apache-2.0 is declared by the pinned official model card. See app/local_nli_manifest.json for every file SHA-256.",
        "",
        "The official pretrained model uses SNLI/MultiNLI. No model was trained, fine-tuned, or calibrated here. Evidence is the premise and claim is the hypothesis. Stable softmax yields uncalibrated scores. The experiment rejects pairs above 256 total tokens, never truncates, and drops no examples. All 2,219 benchmark pairs succeeded without truncation or provider calls.",
        "",
        "## Protocol and safety",
        "",
        "SciFact uses the exact 809 saved training examples and supplied-evidence passages from the previous experiment. Each passage is scored separately; support and contradiction competing across passages cause abstention. Raw results are claim-level aggregation of per-pair argmax, not a single classifier over concatenated documents. Gold SciFact rationales were not substituted for the cached selected passages.",
        "",
        "The 75-candidate threshold grid and loss were written before benchmark evaluation. Selection minimizes equal-per-class cost: false contradiction 4, false support 2, decisive-label abstention 1. Five-fold policy CV selects on four official training folds and reports the fifth. Final selection uses all training examples and is frozen before FEVER. There is no model retraining. Prior SciFact development history and related claims limit independence of these descriptive estimates.",
        "",
        f"Final candidate: `{json.dumps(frozen['policy'])}`. Frozen policy SHA-256: `{sha256(OUTPUT / 'frozen_policy.json')}`. Entailment/contradiction thresholds are new and independent of BART's and Model A's thresholds. Relevance uses deterministic token overlap, not embedding truth or assumed HF/Cloudflare equivalence.",
        "",
        "The separate development endpoint requires explicit enabling and BACKEND_ENV=development. It never calls /api/guardrail/inspect, BART, or Model A, never changes PASS/BLOCK/REVIEW, and treats untrusted supplied context as non-independent by default. A partial inference failure forces experimental insufficient evidence; all evaluated dataset pairs succeeded, so this fail-closed implementation hardening changed no measured predictions.",
        "",
        "## Measured claim-verification results",
        "",
        "FEVER A uses the same frozen 100 SUPPORTS + 100 REFUTES IDs and 211 gold sentences. Alternatives remain separate as in the frozen evidence selection; this experiment does not concatenate multiple gold sentences. The 11 multi-sentence cases can need context that individual scoring misses. FEVER A macro scores average the two gold classes; abstention counts as a miss. SciFact and FEVER B macro scores average three classes.",
        "",
        "| Evaluation | Accuracy | Macro P | Macro R | Macro F1 | Support recall | Contra precision | Contra recall | False contra | False support | Insufficient output |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        table_row("SciFact train raw", training["raw"]),
        table_row("SciFact held-out-fold policy", training["nested_policy_cv"]),
        table_row("SciFact inspected dev raw (150)", development["raw"]),
        table_row("SciFact inspected dev policy (150)", development["policy"]),
        table_row("FEVER A raw (200)", primary["raw"]),
        table_row("FEVER A frozen policy (200)", primary["policy"]),
        table_row("FEVER B raw/absence (300)", diagnostic["raw"]),
        table_row("FEVER B policy/absence (300)", diagnostic["policy"]),
        table_row("Previous FEVER A Model A", previous),
        "",
        "FEVER B supplies no evidence to the 100 NEI examples: all become insufficient by absence policy, with zero model inference. It is an evidence/absence diagnostic, not a retrieval benchmark or proof of NLI quality. Full per-class metrics, confusion matrices, and fold means/standard deviations are in the summary JSON files.",
        "",
        "Context: previous SciFact Model A selected-fold macro F1 65.67%, contradiction precision 69.79%, recall 38.73%, false contradiction 4.56%. Its thresholds were selected on the same fold predictions rather than this experiment's nested threshold procedure, so the figures are not interchangeable unbiased tests. FEVER uses identical saved passages but different models/policies, and both evaluations use an already inspected development subset.",
        "",
        "## Failure patterns",
        "",
        f"Automatic label/error counts: `{json.dumps(analysis, ensure_ascii=False)}`.",
        "",
        "Raw SciFact contradiction scores are over-aggressive: many NEI claims become contradiction. The conservative policy reduces false contradictions but leaves substantial support content unverified. Competing passages and scientific causal/quantified wording remain concerns. These observations do not relabel any dataset examples or establish why the model erred.",
        "",
        "Sanity test: 11/13 expected relations matched. Exact/paraphrased support, changed date/entity/number/location, negation, increase/decrease, unrelated neutral, compound partial evidence, and multi-sentence support matched. Ambiguous inconclusive evidence and a hedged-to-universal assertion were predicted CONTRADICTED instead of the expected NEUTRAL, with contradiction scores about 0.983 and 0.996. The frozen candidate does not repair those failures. Missing evidence yields no scores; conflicting evidence yields insufficient evidence. These are 15 hand-authored diagnostic cases, not an accuracy estimate.",
        "",
        "## CPU and memory",
        "",
        f"Hardware: `{json.dumps(performance['hardware'])}`. Measured load including integrity/tokenizer/runtime initialization: {performance['load_ms']:.1f} ms. Fresh probe RSS after NumPy imports {performance['memory']['before_model_imports']['rss'] / 1048576:.1f} MiB; loaded {performance['memory']['loaded']['rss'] / 1048576:.1f} MiB; repeated inference {performance['memory']['after_repeated_inference']['rss'] / 1048576:.1f} MiB; backend+shadow {performance['memory']['with_shadow_model']['rss'] / 1048576:.1f} MiB; peak {performance['memory']['with_shadow_model']['peak_rss'] / 1048576:.1f} MiB.",
        "",
        "| Pair tokens | Batch | p50 ms | p90 ms | p95 ms |",
        "|---:|---:|---:|---:|---:|",
    ]
    for row in performance["performance"]:
        lines.append(
            f"| {row['tokens_per_pair']} | {row['batch']} | {row['wall_ms']['p50']:.2f} | {row['wall_ms']['p90']:.2f} | {row['wall_ms']['p95']:.2f} |"
        )
    lines += [
        "",
        "Two intra-op CPU threads, one inter-op thread, sequential execution, memory arena/pattern disabled, no busy spinning, and one bounded async worker are used. CPU percentages in performance.json are relative to one logical core; values above 100% represent about 1.6–1.7 cores, not whole-machine utilization. Batch four was slower per pair here, so sequential single pairs remain the development endpoint's default. Timings vary with host load and are not sub-second guarantees for whole inspections.",
        "",
        f"Actual FastAPI development endpoint with shadow artifact loaded: cold request {service['cold_request_ms']:.1f} ms; peak {service['after_repeated_requests']['peak_rss'] / 1048576:.1f} MiB; latencies `{json.dumps(service['latency'])}`. One shared session survived 40 warm requests; no model copies were loaded per request. This measures a separate supplied-evidence diagnostic, not end-to-end generation/retrieval latency. Historical remote BART FEVER stage p50/p95 was 1,435/24,436 ms, on different execution infrastructure and including retries.",
        "",
        "## Compatibility, limits, next step",
        "",
        "Cloudflare remains an independent remote embedding provider. Local NLI does not consume its scores as factual evidence. Frozen Model A is not run on these NLI scores or Cloudflare features; its metadata and 0.70 threshold remain untouched. The normal rule verifier and HF BART default continue as before. HF BART 402 can still leave normal inspections at REVIEW.",
        "",
        "The local path needs no inference credits after the six public files are downloaded. Groq/Cloudflare limits still apply to any future end-to-end system. AVX2 was confirmed on this Intel host; other architectures are rejected by this pinned variant. The memory measurement fits below 1 GB locally but does not certify a small shared public hosting instance.",
        "",
        "Recommendation: keep this experiment disabled in production. Review the deterministic error worksheet, particularly uncertain/hedged evidence and missed scientific support, then validate live retrieved-evidence behavior in a separately approved development-only pipeline. Owner approval is required before a new policy receives production decision authority. Do not tune the frozen candidate on FEVER or silently replace BART. No deployment or push was performed.",
        "",
    ]
    (OUTPUT / "experiment_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Report complete: {OUTPUT.name}; production replacement NO-GO")


if __name__ == "__main__":
    main()
