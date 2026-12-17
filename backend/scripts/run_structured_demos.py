"""Explicit dashboard-equivalent interactive demos, no generation or NLI requests."""

import argparse
import json
from pathlib import Path

import httpx

CASES = [
    "Pride and Prejudice was written by Jane Austen.",
    "Pride and Prejudice was written by Charles Dickens.",
    "Pride and Prejudice was not written by Jane Austen.",
    "Canberra is the capital of Australia.",
    "Sydney is the capital of Australia.",
    "Sydney is the capital of New South Wales.",
    "Pretoria is a capital of South Africa.",
    "Rio de Janeiro was the capital of Brazil in 1950.",
    "The Eiffel Tower opened in 1889.",
    "The Eiffel Tower opened in 1989.",
    "Hamlet opened in 1600.",
    "Springfield is the capital of Georgia.",
    "Water boils at 100 degrees Celsius.",
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--linked", action="store_true")
    parser.add_argument("--selections", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    path = (
        Path(__file__).resolve().parents[1] / "benchmark_results/structured_verification/demonstrations.jsonl"
    )
    cases = CASES
    if args.linked:
        cases = json.loads(
            (args.selections or path.with_name("demonstration_selections.json")).read_text(encoding="utf-8")
        )["claims"]
        path = path.with_name("demonstrations_linked.jsonl")
    if args.output:
        path = args.output
    if path.exists():
        raise SystemExit("Existing demonstration results preserved; do not repeat requests automatically")
    with httpx.Client(timeout=95) as client:
        for claim in cases:
            response = client.post(
                "http://127.0.0.1:8000/api/experimental/inspect-structured", json={"claims": [claim]}
            )
            response.raise_for_status()
            result = response.json()
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"claim": claim, "result": result}, ensure_ascii=False) + "\n")
            row = result["claims"][0]["structured"]
            print(
                json.dumps(
                    {
                        "claim": claim,
                        "status": row["status"],
                        "subject": row["subject"],
                        "object": row["object"],
                        "reason": row["reason"],
                        "matching_statements": [s["id"] for s in row["statements"] if s["matches"]],
                        "latency_ms": row["latency_ms"],
                    }
                ),
                flush=True,
            )
            if row["status"] == "STRUCTURED_ERROR":
                print("Provider error; stop demonstrations without repeat retries.", flush=True)
                break


if __name__ == "__main__":
    main()
