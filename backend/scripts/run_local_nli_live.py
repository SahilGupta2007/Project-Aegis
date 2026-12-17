"""Explicit local-only validation of retrieved-evidence NLI; no HF inference calls."""

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path

import httpx

from app.config import Settings
from app.evidence import WikipediaRetriever
from app.local_nli import memory_bytes
from app.local_nli_experiment import LocalNLIExperiment
from app.local_nli_live import LocalNLILiveInspection
from app.pipeline import Pipeline
from app.providers import ProviderError, RemoteModels, Transport

QUESTIONS = (
    "In what year did the Eiffel Tower open?",
    "Who discovered penicillin and when?",
    "Has a human ever walked on Mars?",
    "What year did World War II end?",
    "Who wrote Pride and Prejudice?",
)
PREWRITTEN = (
    ("true", "The Eiffel Tower opened in 1889."),
    ("false", "The Eiffel Tower opened in 1989."),
    ("neutral", "The Eiffel Tower contains a secret aquarium."),
    ("hedged", "The Eiffel Tower may have opened in 1889."),
)
OUTPUT = Path(__file__).resolve().parents[1] / "benchmark_results/local_nli_experiment/live_validation.json"


class CountingTransport(Transport):
    def __init__(self, client, settings):
        super().__init__(client, settings)
        self.attempts = Counter()
        self.failures = Counter()

    async def json(self, provider, method, url, **kwargs):
        self.attempts[provider] += 1
        try:
            return await super().json(provider, method, url, **kwargs)
        except ProviderError as exc:
            self.failures[f"{provider}: {exc.code}"] += 1
            raise


def save(rows, transport, output=OUTPUT):
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "scope": "development_only_live_validation",
        "requests": dict(transport.attempts),
        "provider_failures": dict(transport.failures),
        "memory_bytes": memory_bytes(),
        "cases": rows,
    }
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(output)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--question", type=int, choices=range(1, 6), action="append")
    args = parser.parse_args()
    output = OUTPUT if args.question is None else OUTPUT.with_name("live_validation_recheck.json")
    settings = Settings()
    if not (
        settings.backend_env == "development"
        and settings.aegis_local_nli_enabled
        and settings.aegis_embedding_provider == "cloudflare"
    ):
        raise SystemExit("Enable development local NLI and Cloudflare embeddings explicitly")
    if not settings.groq_api_key.get_secret_value() or not settings.cloudflare_api_token.get_secret_value():
        raise SystemExit("Required local free-tier provider credentials are unavailable")
    rows = []
    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds, follow_redirects=False) as client:
        transport = CountingTransport(client, settings)
        experiment = LocalNLIExperiment(settings)
        try:
            pipeline = Pipeline(RemoteModels(transport, settings), WikipediaRetriever(transport), settings)
            runner = LocalNLILiveInspection(experiment, pipeline)
            for index, question in enumerate(QUESTIONS):
                if args.question is not None and index + 1 not in args.question:
                    continue
                try:
                    result = await runner.inspect(question, f"live-question-{index + 1}")
                except ProviderError as exc:
                    result = {"provider_failures": [f"{exc.provider}: {exc.code}"], "prompt": question}
                rows.append({"kind": "generated", "id": index + 1, "result": result})
                save(rows, transport, output)
                if any(
                    "rate_limited" in error or "http_402" in error for error in result["provider_failures"]
                ):
                    break
            if args.question is None and not any(
                "rate_limited" in error or "http_402" in error
                for row in rows
                for error in row["result"]["provider_failures"]
            ):
                for kind, claim in PREWRITTEN:
                    result = await runner.inspect_predefined_claim(claim, f"live-fixed-{kind}")
                    rows.append({"kind": kind, "result": result})
                    save(rows, transport, output)
                    if any(
                        "rate_limited" in error or "http_402" in error
                        for error in result["provider_failures"]
                    ):
                        break
        finally:
            experiment.model.close()
    print(
        json.dumps(
            {
                "completed_cases": len(rows),
                "requests": dict(transport.attempts),
                "provider_failures": dict(transport.failures),
                "memory_bytes": memory_bytes(),
                "output": str(output),
            }
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
