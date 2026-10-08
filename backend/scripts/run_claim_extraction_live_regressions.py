from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import httpx

from app.config import Settings
from app.providers import ProviderError, RemoteModels, Transport
from app.text import coverage

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "benchmark_results" / "claim_extraction"
QUESTIONS = {
    "eiffel": "In what year did the Eiffel Tower open?",
    "fleming": "Who discovered penicillin?",
    "mars": "Who was the first person to walk on Mars?",
}


async def run(case: str, label: str) -> None:
    settings = Settings(max_concurrency=1)
    selected = QUESTIONS if case == "all" else {case: QUESTIONS[case]}
    rows = []
    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        models = RemoteModels(Transport(client, settings), settings)
        items = list(selected.items())
        for index, (name, question) in enumerate(items):
            try:
                generation, diagnostics = await models.generate(question)
                factual = [
                    claim for claim in generation.claims if claim.verifiable and claim.claim_type == "factual"
                ]
                _, coverage_warning = coverage(generation.answer, [claim.text for claim in factual], question)
                rows.append(
                    {
                        "case": name,
                        "question": question,
                        "answer": generation.answer,
                        "claim_count": len(generation.claims),
                        "factual_claim_count": len(factual),
                        "claims": [
                            {
                                **claim.model_dump(),
                                "grounding_mode": (
                                    "CONTEXTUALIZED" if claim.contextualized else "ANSWER_GROUNDED"
                                ),
                            }
                            for claim in generation.claims
                        ],
                        "coverage_warning": coverage_warning,
                        "grounding_warning": diagnostics.grounding_warning,
                        "retry_count": diagnostics.retry_count,
                        "discarded_claim_count": diagnostics.discarded_claim_count,
                        "discard_reasons": list(diagnostics.discard_reasons),
                        "provenance_failure_count": diagnostics.provenance_failures,
                        "provenance_repair_count": diagnostics.provenance_repairs,
                        "failure_categories": list(diagnostics.failure_categories),
                        "extraction_mode": diagnostics.extraction_mode,
                        "contextualization_used": any(claim.contextualized for claim in generation.claims),
                        "final_extraction_status": ("FAILED" if diagnostics.extraction_failed else "SUCCESS"),
                        "provider_error": None,
                    }
                )
            except ProviderError as exc:
                rows.append(
                    {
                        "case": name,
                        "question": question,
                        "provider_error": f"{exc.provider}: {exc.code}",
                        "retry_after_seconds": exc.retry_after_seconds,
                    }
                )
                if exc.code == "rate_limited":
                    rows.extend(
                        {
                            "case": pending_name,
                            "question": pending,
                            "provider_error": "not_run_after_groq_rate_limit",
                        }
                        for pending_name, pending in items[index + 1 :]
                    )
                    break
    suffix = "regressions" if case == "all" else f"regression_{case}"
    output = OUTPUT_DIR / f"live_{label}_{suffix}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(rows, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run generation-to-extraction live regressions")
    parser.add_argument("--case", choices=("all", *QUESTIONS), default="all")
    parser.add_argument("--label", default="v2")
    args = parser.parse_args()
    asyncio.run(run(args.case, args.label))
