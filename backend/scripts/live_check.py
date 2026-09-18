"""Opt-in live checks. Uses configured API credentials; prints only bounded public test results.

Run from backend: python scripts/live_check.py --stage verifier
Stages: wikimedia, verifier, inspections, contradiction. No resources are provisioned.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from uuid import uuid4

import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import Settings  # noqa: E402
from app.deterministic import check, strong_conflict  # noqa: E402
from app.evidence import WIKIPEDIA_API, WikipediaRetriever  # noqa: E402
from app.pipeline import Pipeline  # noqa: E402
from app.providers import ProviderError, RemoteModels, Transport  # noqa: E402
from app.schemas import NLI, InspectRequest  # noqa: E402
from app.verifier import response_verdict, verify_claim  # noqa: E402

CASES = [
    (
        "entailment",
        "The Eiffel Tower was completed in 1889 and opened to the public that year.",
        "The Eiffel Tower opened in 1889.",
    ),
    ("contradiction", "The Eiffel Tower opened in 1889.", "The Eiffel Tower opened in 1989."),
    ("neutral", "The Eiffel Tower opened in 1889.", "The Eiffel Tower is painted every five years."),
    ("negation", "The experiment did not succeed.", "The experiment succeeded."),
    ("neutral_subject", "Alexander Fleming discovered penicillin.", "Alexander Fleming liked jazz."),
]


def emit(value: dict) -> None:
    print(json.dumps(value, ensure_ascii=True))


async def run(stage: str) -> None:
    config = Settings()
    async with httpx.AsyncClient(
        timeout=config.request_timeout_seconds,
        follow_redirects=False,
        limits=httpx.Limits(max_connections=config.max_concurrency),
    ) as client:
        transport = Transport(client, config)
        models = RemoteModels(transport, config)
        retriever = WikipediaRetriever(transport)
        if stage == "wikimedia":
            # Use the same bounded transport as serving; report codes, never raw provider bodies.
            for query in ["Eiffel Tower", "Alexander Fleming", "Mars human landing"]:
                try:
                    raw = await transport.json(
                        "wikipedia",
                        "GET",
                        WIKIPEDIA_API,
                        params={
                            "action": "query",
                            "format": "json",
                            "formatversion": 2,
                            "list": "search",
                            "srsearch": query,
                            "srlimit": 3,
                        },
                        headers={"User-Agent": config.wikimedia_user_agent, "Accept": "application/json"},
                        timeout=config.evidence_timeout_seconds,
                    )
                    emit(
                        {
                            "query": query,
                            "http_status": 200,
                            "results": len(raw.get("query", {}).get("search", [])),
                        }
                    )
                except ProviderError as exc:
                    emit({"query": query, "error": exc.code, "results": None})
            return
        if stage == "verifier":
            for case, premise, claim in CASES:
                try:
                    signal = await models.verify(premise, claim)
                    emit({"case": case, "mode": models.verification_mode, **signal.model_dump()})
                except ProviderError as exc:
                    emit({"case": case, "error": exc.code})
            return
        if stage == "inspections":
            pipeline = Pipeline(models, retriever, config)
            for prompt in [
                "In what year did the Eiffel Tower open?",
                "Who was the first person to walk on Mars?",
                "Who discovered penicillin?",
            ]:
                try:
                    result = await asyncio.wait_for(
                        pipeline.inspect(InspectRequest(prompt=prompt), str(uuid4())),
                        timeout=config.inspection_timeout_seconds,
                    )
                    emit(result.model_dump())
                except ProviderError as exc:
                    emit({"prompt": prompt, "error": exc.code})
                except asyncio.TimeoutError:
                    emit({"prompt": prompt, "error": "inspection_timeout"})
            return
        # Deliberate false claim only in this development probe; evidence is always retrieved live.
        claim = "The Eiffel Tower opened in 1989."
        failures = []
        try:
            evidence = await retriever.retrieve(claim)
        except ProviderError as exc:
            evidence = []
            failures.append(f"{exc.provider}: {exc.code}")
        if evidence:
            try:
                vectors = await models.embed([claim, *[e.snippet for e in evidence]])
                for e, vector in zip(evidence, vectors[1:], strict=True):
                    e.retrieval_score = float(np.clip(np.dot(vectors[0], vector), 0, 1))
                    e.ranking_method = "embedding"
            except ProviderError as exc:
                failures.append(f"{exc.provider}: {exc.code}")
            evidence = sorted(evidence, key=lambda e: e.retrieval_score, reverse=True)[
                : config.max_evidence_per_claim
            ]
            for e in evidence:
                e.verification_mode = models.verification_mode
                try:
                    signal = await models.verify(e.snippet, claim)
                    if isinstance(signal, NLI):
                        e.nli = signal
                    else:
                        e.evidence_support_score = signal.evidence_support_score
                except ProviderError as exc:
                    e.verifier_error = exc.code
                    failures.append(f"{exc.provider}: {exc.code}")
                e.mismatches = check(claim, e.snippet)
                e.deterministic_conflict = strong_conflict(claim, e.snippet)
        result = verify_claim(0, claim, evidence, models.verification_mode)
        verdict, reasons = response_verdict([result], 0.75, False, failures)
        emit(
            {
                "probe": "live_retrieved_contradiction",
                "claim": result.model_dump(),
                "verdict": verdict,
                "reasons": reasons,
                "failures": failures,
                "embedding_and_verifier_exercised": bool(evidence),
            }
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage", required=True, choices=["wikimedia", "verifier", "inspections", "contradiction"]
    )
    asyncio.run(run(parser.parse_args().stage))
