"""Offline report/blank annotation sheet from the unchanged cases and saved public traces."""

import argparse
import asyncio
import csv
import hashlib
import json
from collections import Counter

import numpy as np

from app.structured_verification import StructuredVerifier, parse_claim
from benchmarks.structured_transport import read_records, utc_now
from scripts.run_structured_verification import (
    OUTPUT,
    RESULTS_ROOT,
    ROOT,
    latest_attempts,
    metrics,
    nli_completed,
    save,
    structured_completed,
    summarize,
)


def reference_status(statement):
    refs = statement.get("references", [])
    if not refs:
        return "unreferenced"
    keys = {key for ref in refs for key in ref.get("snaks", {})}
    return (
        "import_or_retrieval_only_no_external_reference"
        if keys <= {"P143", "P813"}
        else "external_reference_record_not_independently_checked"
    )


def scored(rows, key):
    result = metrics(rows, key)
    correct = sum(r[key] == r["label"] for r in rows)
    result.update(
        reference_label_matches=correct,
        reference_label_match_rate=correct / len(rows) if rows else None,
        resolved_coverage=result["resolved"] / len(rows) if rows else None,
        resolved_reference_precision=(result["supported_correct"] + result["contradicted_correct"])
        / result["resolved"]
        if result["resolved"]
        else None,
    )
    return result


class SavedEntities:
    """Replay already selected entity identities; not an automatic entity-resolution test."""

    def __init__(self, saved):
        self.saved = saved

    async def resolve(self, name, prop=None):
        entity = self.saved["subject" if prop else "object"]
        return entity, [entity]

    async def statements(self, qid, prop):
        return [
            {
                "id": s["id"],
                "rank": s["rank"],
                "mainsnak": {"property": prop, "snaktype": s["snaktype"], "datavalue": {"value": s["value"]}},
                "qualifiers": s["qualifiers"],
                "references": s["references"],
            }
            for s in self.saved["statements"]
        ]


async def demonstration_pack():
    source = RESULTS_ROOT / "demonstrations_resolved.jsonl"
    pack_path = OUTPUT / "demonstration_fixtures.json"
    if source.exists():
        rows = read_records(source)
        source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    else:
        # The public curated pack is sufficient; ignored raw captures are not required.
        previous = json.loads(pack_path.read_text(encoding="utf-8"))
        rows = [
            {
                "claim": r["claim"],
                "result": {"request_id": r["original_request_id"], "claims": [{"structured": r["result"]}]},
            }
            for r in previous["cases"]
        ]
        source_hash = previous["source_sha256"]
    policy_hash = hashlib.sha256((ROOT / "app/structured_verification.py").read_bytes()).hexdigest()
    frozen = json.loads((OUTPUT / "run_metadata.json").read_text(encoding="utf-8"))
    if policy_hash != frozen["implementation_sha256"]:
        raise ValueError("Saved demonstration requires the frozen verifier implementation")
    demos = []
    for row in rows:
        saved = row["result"]["claims"][0]["structured"]
        replay = await StructuredVerifier(SavedEntities(saved)).verify(row["claim"])
        for statement in replay["statements"]:
            statement["reference_status"] = reference_status(statement)
        demos.append(
            {
                "claim": row["claim"],
                "origin": "saved_live_API_fixture_policy_replay",
                "entity_selection": "previously developer-selected; not user-selected benchmark data",
                "original_request_id": row["result"]["request_id"],
                "original_retrieved_at": None,
                "timestamp_note": "Historical capture did not store a retrieval timestamp; not reconstructed from file times.",
                "original_status": saved["status"],
                "replay_status_unchanged": saved["status"] == replay["status"],
                "result": replay,
            }
        )
    pack = {
        "created_at": utc_now(),
        "source_sha256": source_hash,
        "policy_sha256": policy_hash,
        "network_requests": 0,
        "cases": demos,
    }
    save(pack_path, pack)
    return pack


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--demo", action="store_true", help="Offline replay of saved assisted API fixtures; no network"
    )
    args = parser.parse_args()
    if args.demo:
        pack = await demonstration_pack()
        for row in pack["cases"]:
            result = row["result"]
            print(
                json.dumps(
                    {
                        "origin": row["origin"],
                        "claim": row["claim"],
                        "status": result["status"],
                        "subject": result["subject"],
                        "property": (result.get("parsed") or {}).get("property_id"),
                        "object": result["object"],
                        "reason": result["reason"],
                        "statements": [
                            {
                                k: s[k]
                                for k in (
                                    "id",
                                    "value",
                                    "qualifiers",
                                    "matches",
                                    "source_url",
                                    "reference_status",
                                )
                            }
                            for s in result["statements"]
                        ],
                    },
                    ensure_ascii=False,
                )
            )
        return
    spec_path = RESULTS_ROOT / "validation_cases.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    frozen = json.loads((OUTPUT / "run_metadata.json").read_text(encoding="utf-8"))
    assert hashlib.sha256(spec_path.read_bytes()).hexdigest() == frozen["cases_sha256"]
    assert (
        hashlib.sha256((ROOT / "app/structured_verification.py").read_bytes()).hexdigest()
        == frozen["implementation_sha256"]
    )
    latest = latest_attempts(read_records(OUTPUT / "predictions.jsonl"))
    save(OUTPUT / "summary.json", summarize(latest))
    by_id = {r["id"]: r for r in latest}
    rows = []
    for case in spec["cases"]:
        row = by_id.get(case["id"])
        structured = row["structured"] if row else None
        if structured:
            for statement in structured.get("statements", []):
                statement["reference_status"] = reference_status(statement)
        rows.append(
            {
                **case,
                "eligible": (parsed := parse_claim(case["claim"])) is not None and not parsed.uncertain,
                "expected_relation": parsed.property_id if parsed else None,
                "structured": structured,
                "structured_evaluated": structured_completed(row) if row else False,
                "nli_evaluated": nli_completed(row) if row else False,
                "nli_origin": row.get("nli_origin") if row else None,
                "nli": row["nli"] if row else None,
                "combined": row["combined_label"]
                if row and structured_completed(row) and nli_completed(row)
                else None,
                "evaluated_at": row.get("evaluated_at") if row else None,
            }
        )
    save(
        OUTPUT / "case_results.json",
        {
            "label_provenance": "developer-authored reference expectations, not independent human annotations",
            "cases_sha256": frozen["cases_sha256"],
            "cases": rows,
        },
    )
    annotation = OUTPUT / "annotation_sheet.csv"
    # Never overwrite manual selections or review labels on report regeneration.
    if not annotation.exists():
        fields = [
            "id",
            "claim",
            "label",
            "reference",
            "expected_relation",
            "structured_status",
            "structured_reason",
            "subject",
            "object",
            "statements",
            "nli_status",
            "selected_subject_qid",
            "selected_object_qid",
            "selected_by",
            "selected_at",
            "review_entity_correct",
            "review_relation_correct",
            "review_temporal_applicable",
            "review_statement_entails",
            "review_reference_accuracy",
            "review_final_label",
            "review_notes",
        ]
        with annotation.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for r in rows:
                s = r["structured"] or {}
                writer.writerow(
                    {
                        **{k: r[k] for k in ("id", "claim", "label", "reference", "expected_relation")},
                        "structured_status": s.get("status"),
                        "structured_reason": s.get("reason"),
                        "subject": json.dumps(s.get("subject")),
                        "object": json.dumps(s.get("object")),
                        "statements": json.dumps(s.get("statements", [])),
                        "nli_status": (by_id.get(r["id"]) or {}).get("nli_label"),
                    }
                )
    valid_structured = [r for r in latest if structured_completed(r)]
    valid_nli = [r for r in latest if nli_completed(r)]
    sessions = {r["session_id"] for r in read_records(OUTPUT / "predictions.jsonl") if r.get("evaluated_at")}
    accounting = {}
    for r in read_records(OUTPUT / "provider_accounting_history.jsonl"):
        if r["session_id"] in sessions:
            accounting[r["session_id"]] = r
    counts = {
        name: dict(sum((Counter(s.get(name, {})) for s in accounting.values()), Counter()))
        for name in ("wikidata", "nli")
    }
    events = read_records(OUTPUT / "wikidata_events.jsonl")
    demos = await demonstration_pack()
    summary = {
        "created_at": utc_now(),
        "target": 30,
        "structured_completed": len(valid_structured),
        "nli_completed": len(valid_nli),
        "eligible": sum(r["eligible"] for r in rows),
        "automatic": {
            "completed": len(valid_structured),
            "all_claims": scored(valid_structured, "structured_label")
            if len(valid_structured) == 30
            else None,
            "eligible_claims": scored([r for r in valid_structured if r["eligible"]], "structured_label")
            if len(valid_structured) == 30
            else None,
        },
        "assisted": {
            "completed": 0,
            "metrics": None,
            "reason": "No explicitly recorded user-selected QIDs for these frozen 30 cases. Older developer-assisted demonstrations are separate.",
        },
        "local_nli": scored(valid_nli, "nli_label") if len(valid_nli) == 30 else None,
        "local_nli_eligible": scored([r for r in valid_nli if r["eligible"]], "nli_label")
        if len(valid_nli) == 30
        else None,
        "combined": None
        if len(valid_structured) != 30 or len(valid_nli) != 30
        else scored(latest, "combined_label"),
        "provider_usage_this_sprint": counts,
        "fresh_maxlag_responses": sum(e.get("api_error", {}).get("code") == "maxlag" for e in events),
        "last_wikidata_event": events[-1] if events else None,
        "local_nli_degraded_case_ids": [r["id"] for r in latest if r["nli"].get("provider_failures")],
        "nli_latency_ms_mixed_live_and_cached": {
            phase: {
                "p50": float(np.percentile([r["nli"]["latency_ms"][phase] for r in valid_nli], 50)),
                "p95": float(np.percentile([r["nli"]["latency_ms"][phase] for r in valid_nli], 95)),
            }
            for phase in ("wikipedia", "cloudflare", "tokenization", "onnx_inference", "total")
        }
        if valid_nli
        else None,
        "memory_last_invocation": json.loads(
            (OUTPUT / "provider_accounting.json").read_text(encoding="utf-8")
        ).get("memory_current"),
        "saved_fixture_demos": {
            "count": len(demos["cases"]),
            "statuses": dict(Counter(r["result"]["status"] for r in demos["cases"])),
            "all_statuses_unchanged": all(r["replay_status_unchanged"] for r in demos["cases"]),
            "not_frozen_evaluation": True,
        },
        "decision": "NO-GO for a measured automatic-reliability release while structured evaluation is incomplete; retain experimental assisted tool",
        "limitations": [
            "Structured/NLI reliability comparison unavailable until both complete.",
            "Developer-authored reference expectations; no independent human validation.",
            "Wikidata reference records are exposed, not independently fact-checked.",
            "No threshold, model, entity resolver, claim text, label or production authority changed.",
        ],
    }
    save(OUTPUT / "validation_summary.json", summary)
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "structured_completed",
                    "nli_completed",
                    "fresh_maxlag_responses",
                    "local_nli",
                    "provider_usage_this_sprint",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
