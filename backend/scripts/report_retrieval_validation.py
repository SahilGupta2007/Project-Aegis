"""Describe saved public-case outcomes without calling providers or assigning semantic judgments."""

import json
from collections import Counter

import numpy as np

from benchmarks.retrieval_validation import RESULTS, reference_marks, summarize, write_json
from scripts.run_retrieval_validation import frozen_protocol


def percent(value):
    return f"{100 * value:.2f}%"


def main():
    dataset = json.loads((RESULTS / "validation_cases.json").read_text(encoding="utf-8"))
    protocol = json.loads((RESULTS / "protocol.json").read_text(encoding="utf-8"))
    if frozen_protocol(dataset) != protocol:
        raise SystemExit("Frozen implementation or cases changed; report stopped")
    rows = [
        json.loads(line) for line in (RESULTS / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    if len({(row["id"], row["strategy"]) for row in rows}) != len(dataset["cases"]) * 2:
        raise SystemExit("Comparison is incomplete")
    summary = summarize(rows, dataset)
    cases = {case["id"]: case for case in dataset["cases"]}
    reasons, distributions = {}, {}
    case_report = [
        "# Frozen retrieval case results",
        "",
        "Wikipedia excerpts retain their source attribution and are reused under "
        "[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), per "
        "[Wikipedia's reuse terms](https://en.wikipedia.org/wiki/Wikipedia:Copyrights). "
        "Only whitespace is flattened for display; factual text is not rewritten. "
        "Candidate traces also retain source revision IDs and exact extract offsets.",
        "",
        "Reference labels are assistant-authored source-grounded expectations, not independent human judgments. "
        "The saved model outcomes did not define labels. Review fields remain blank. "
        "All scores are uncalibrated and all results experimental.",
        "",
    ]
    for row in rows:
        case = cases[row["id"]]
        reference = dataset["references"][case["family"]]
        result, strategy = row["result"], row["strategy"]
        claim = result["claims"][0]
        reasons.setdefault(strategy, Counter())[claim["reason"]] += 1
        for evidence, mark in zip(
            claim["retrieval_diagnostics"]["candidates"],
            reference_marks(case, reference, claim["retrieval_diagnostics"]["candidates"]),
            strict=True,
        ):
            group = (
                "reference_signature_" + case["label"]
                if mark["decisive_reference_proxy"]
                else "reference_page_other_text"
                if mark["reference_page"]
                else "other_page"
            )
            distributions.setdefault(strategy, {}).setdefault(group, []).append(evidence["retrieval_score"])
        case_report.extend(
            [
                f"## {case['id']} / {strategy} / {case['split']}",
                "",
                f"Claim: {case['claim']}",
                "",
                f"Reference: **{case['label']}** — [{case['family']}]({reference['url']}). {reference['fact']}",
                "",
                f"Experimental output: **{claim['experimental_status']}**; reason: `{claim['reason']}`. "
                f"Matches reference expectation: {claim['experimental_status'] == case['label']}.",
                "",
                f"Queries: {json.dumps(claim['retrieval_diagnostics']['queries'], ensure_ascii=False)}. "
                f"Candidates: {claim['retrieval_diagnostics']['candidate_count']}. "
                f"Embedding status: {result['embedding_status']}. Total: {result['latency_ms']['total']:.2f} ms.",
                "",
                "Search results: "
                + json.dumps(claim["retrieval_diagnostics"].get("search_results", []), ensure_ascii=False),
                "",
            ]
        )
        for evidence in claim["evidence"]:
            signal = evidence.get("local_nli")
            scores = (
                f"E={signal['entailment_score']:.6f}; C={signal['contradiction_score']:.6f}; "
                f"N={signal['neutral_score']:.6f}"
                if signal
                else "No NLI output"
            )
            case_report.extend(
                [
                    f"Source: [{evidence.get('title', 'Wikipedia')}]({evidence.get('url', '')}); "
                    f"embedding relevance={evidence.get('retrieval_score', 0):.4f}; {scores}.",
                    "",
                    f"> {evidence['snippet'].replace(chr(10), ' ')}",
                    "",
                ]
            )
        if not claim["evidence"]:
            case_report.extend(["No evidence passed selection; no fabricated NLI scores.", ""])
        case_report.extend(["Reviewer notes: ", ""])
    write_json(RESULTS / "summary.json", summary)
    observations = {
        "abstention_and_decision_reasons": {key: dict(value) for key, value in reasons.items()},
        "embedding_relevance_distributions": {
            strategy: {
                group: {
                    "count": len(values),
                    "p50": float(np.percentile(values, 50)),
                    "p95": float(np.percentile(values, 95)),
                }
                for group, values in groups.items()
            }
            for strategy, groups in distributions.items()
        },
    }
    write_json(RESULTS / "error_patterns.json", observations)
    sessions = [
        json.loads(line)
        for line in (RESULTS / "provider_accounting.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    counts = Counter()
    for session in sessions:
        counts.update(session["accounting"])
    diagnosis = json.loads((RESULTS / "baseline_diagnosis.json").read_text(encoding="utf-8"))
    provider = {
        "evaluation_and_smoke_requests": dict(counts),
        "initial_diagnosis": diagnosis["accounting"],
        "session_count": len(sessions),
        "peak_rss_bytes": max(row["memory_bytes"]["peak_rss"] for row in sessions),
        "wall_seconds": sum(row["wall_seconds"] for row in sessions),
        "model_load_ms_observations": [
            row["result"]["latency_ms"]["model_loading"]
            for row in rows
            if row["result"]["latency_ms"]["model_loading"] > 0
        ],
        "provider_failures": [
            event for session in sessions for event in session["events"] if event.get("error")
        ],
        "monetary_cost": None,
        "billing_note": "No paid plan/fallback; exact monetary billing not measured.",
    }
    write_json(RESULTS / "provider_summary.json", provider)
    report = [
        "# Frozen evidence retrieval comparison",
        "",
        "All 36 fixed claims completed for both strategies (72 case/strategy records). "
        "The primary held-out comparison is 27 cases; development diagnostics are separate. "
        "Reference expectations are assistant-authored and source-grounded. No independent human validation, "
        "statistical significance, or production readiness is claimed.",
        "",
    ]
    for split in ("held_out", "development", "all"):
        report.extend([f"## {split}", "", "| Metric | Baseline | Candidate v1 |", "| --- | ---: | ---: |"])
        left, right = summary[split]["baseline"], summary[split]["candidate_v1"]
        for name, getter in (
            ("Examples", lambda r: str(r["completed"])),
            ("Support recall", lambda r: percent(r["verification"]["per_class"]["SUPPORTED"]["recall"])),
            (
                "Contradiction recall",
                lambda r: percent(r["verification"]["per_class"]["CONTRADICTED"]["recall"]),
            ),
            (
                "Contradiction precision",
                lambda r: percent(r["verification"]["per_class"]["CONTRADICTED"]["precision"]),
            ),
            ("False contradiction", lambda r: percent(r["verification"]["false_contradiction_rate"])),
            ("False support", lambda r: percent(r["verification"]["false_support_rate"])),
            ("Insufficient-evidence output", lambda r: percent(r["verification"]["abstention_rate"])),
            ("Macro F1 against reference expectations", lambda r: percent(r["verification"]["macro_f1"])),
            (
                "Incorrect support decisions",
                lambda r: str(r["verification"]["incorrect_pass_equivalent_count"]),
            ),
            (
                "Incorrect contradiction decisions",
                lambda r: str(r["verification"]["incorrect_block_equivalent_count"]),
            ),
            (
                "Reference article found in search",
                lambda r: str(r["retrieval"]["correct_reference_article_in_search_count"]),
            ),
            (
                "Selected decisive-reference-signature hits",
                lambda r: str(r["retrieval"]["decisive_reference_hit_at_3_count"]),
            ),
            (
                "Decisive-reference-signature hit rate",
                lambda r: percent(r["retrieval"]["decisive_reference_hit_at_3_rate"]),
            ),
            ("Reference-topic hit count", lambda r: str(r["retrieval"]["reference_topic_found_at_3_count"])),
            (
                "Reference-article precision proxy",
                lambda r: percent(r["retrieval"]["reference_article_precision_at_3_proxy"]),
            ),
            (
                "Other-reference-page selections",
                lambda r: str(r["retrieval"]["wrong_reference_article_selected_count"]),
            ),
            ("Median candidate passages", lambda r: str(r["retrieval"]["median_candidate_passages"])),
            (
                "Total p50 / p95 ms, mixed cache",
                lambda r: f"{r['latency_ms']['total']['p50']:.1f} / {r['latency_ms']['total']['p95']:.1f}",
            ),
            (
                "Wikipedia p50 / p95 ms, mixed cache",
                lambda r: (
                    f"{r['latency_ms']['wikipedia']['p50']:.1f} / {r['latency_ms']['wikipedia']['p95']:.1f}"
                ),
            ),
            (
                "Cloudflare p50 / p95 ms, mixed cache",
                lambda r: (
                    f"{r['latency_ms']['cloudflare']['p50']:.1f} / {r['latency_ms']['cloudflare']['p95']:.1f}"
                ),
            ),
            (
                "ONNX p50 / p95 ms, cache hits excluded from work",
                lambda r: (
                    f"{r['latency_ms']['onnx_inference']['p50']:.1f} / {r['latency_ms']['onnx_inference']['p95']:.1f}"
                ),
            ),
        ):
            report.append(f"| {name} | {getter(left)} | {getter(right)} |")
        report.extend(
            [
                "",
                "Semantic evidence precision@3 and exhaustive recall@3 remain unmeasured; "
                "title/regex signature matches are transparent proxies that can over- or under-count decisive evidence.",
                "",
            ]
        )
    report.extend(
        [
            "## Interpretation and decision",
            "",
            "GO for retaining candidate_v1 as an explicitly selected development comparison; NO-GO for "
            "default or production promotion. Baseline remains the default. The source coverage proxies improve, "
            "but support coverage falls and abstention rises. Zero observed false decisive outputs on this "
            "small set is not evidence that the NLI interpretation problem is solved.",
            "",
            "Observed examples separate the stages: Fleming gains its contiguous named context and support. "
            "Rosetta Stone gains a discovery sentence with entailment .997, yet an unrelated selected passage "
            "containing 'after' causes whole-claim abstention. Octopus three-heart evidence scores entailment .996, "
            "but a true passage about two branchial hearts scores contradiction .994 and triggers conflict review. "
            "Sydney's false national-capital claim still receives raw entailment .865 on state-capital text; "
            "the candidate abstains because another passage contains 'would', not because the model corrected "
            "its national/state distinction. The qualifier guard's broad suppression is safety-compatible but brittle.",
            "",
            "Eiffel replica/other-tower mentions remain eligible; expansion is not sufficient disambiguation. "
            "Ada birth evidence can lose out to incidental birth mentions. Before/after language suppresses "
            "otherwise decisive Voyager date evidence. Uncertain and unestablished compound references "
            "abstained in this sample. No changes to frozen thresholds or guard were made after observing these cases.",
            "",
            "The next authorized work should be review of the saved selected-passage worksheet and evidence "
            "attribution/qualifier scope in a separate protocol. This experiment does not authorize policy tuning, "
            "model training, deployment, or giving NLI production authority.",
            "",
            "## Expansion versus same-pool selection",
            "",
            "On the identical baseline pool, the candidate selection gate retains "
            f"{summary['all']['baseline']['retrieval']['same_baseline_pool_candidate_rank_decisive_hits']} "
            "of the baseline's nine signature-hit cases. Expanded retrieval/context reaches eighteen. "
            "The coverage gain therefore comes from retrieving/contextualizing more source text, not from evidence "
            "that a different embedding rank alone recovers missing information.",
            "",
            "## Resource accounting",
            "",
            "```json",
            json.dumps(provider, indent=2),
            "```",
            "",
            f"Peak measured process RSS: {provider['peak_rss_bytes'] / 1024**2:.1f} MiB. "
            "This is a local process measurement, not a 512 MiB hosting guarantee. "
            "Cold request budgets are two Wikipedia calls baseline versus at most four candidate; caches "
            "and shared subject families reduce actual counts. Baseline runs first. Mixed-cache latencies "
            "are operational observations, not randomized cold-provider benchmarks.",
            "",
            "Detailed reference labels, search results, selected passages, source URLs, and all three scores "
            "are in case_results.md. Provider payload caches and raw traces stay local/ignored.",
            "",
        ]
    )
    (RESULTS / "case_results.md").write_text("\n".join(case_report), encoding="utf-8")
    (RESULTS / "final_report.md").write_text("\n".join(report), encoding="utf-8")
    print(
        json.dumps(
            {
                "records": len(rows),
                "peak_rss_mib": provider["peak_rss_bytes"] / 1024**2,
                "accounting": dict(counts),
            }
        )
    )


if __name__ == "__main__":
    main()
