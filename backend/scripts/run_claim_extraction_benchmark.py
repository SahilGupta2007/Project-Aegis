from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
from collections import deque
from pathlib import Path
from time import monotonic
from typing import Awaitable, Callable

import httpx

from app.claim_extraction import EXTRACTOR_PROMPT_VERSION, GROUNDING_GUARD_VERSION
from app.config import Settings
from app.providers import CLAIM_INSTRUCTION, RemoteModels, Transport, retry_after_seconds
from benchmarks.claim_extraction.dataset import deterministic_sample, load_split
from benchmarks.claim_extraction.evaluator import evaluate
from benchmarks.claim_extraction.matcher import MATCH_THRESHOLD, MATCHER_VERSION, match_claims
from benchmarks.claim_extraction.metrics import duplicate_indices, summarize, suspicious_extraction

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / ".benchmark_data" / "claim_extraction_source" / "feverfact" / "test.jsonl"
DEFAULT_OUTPUT = ROOT / "benchmark_results" / "claim_extraction"
MAX_RATE_LIMIT_RETRIES = 3
MAX_TOTAL_RATE_LIMIT_WAIT_SECONDS = 180.0
TOKEN_PRESSURE_RATIO = 0.10
TOKEN_ESTIMATE_WINDOW = 8
TOKEN_SAFETY_FACTOR = 1.25
DEFAULT_UNKNOWN_WAIT_SECONDS = 1.0
WAIT_SAFETY_SECONDS = 0.25


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark the production Aegis claim extractor")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--label", choices=("baseline", "improved", "v2", "hybrid"), required=True)
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--concurrency", type=int, default=3)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--summarize-only", action="store_true")
    return parser.parse_args()


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def write_rows(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def sample_hash(records: list) -> str:
    payload = json.dumps([record.example_id for record in records], separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def run_metadata(args: argparse.Namespace, records: list, settings: Settings) -> dict:
    return {
        "metadata_version": 1,
        "label": args.label,
        "dataset": "FEVERFact",
        "dataset_commit": "aa994ea19cad46698b3a3216e64eddc74e4c68a7",
        "split": args.data.stem,
        "sample_size": args.limit,
        "seed": args.seed,
        "sample_ids": [record.example_id for record in records],
        "sample_hash_sha256": sample_hash(records),
        "extractor_prompt_version": EXTRACTOR_PROMPT_VERSION,
        "extractor_prompt_sha256": hashlib.sha256(CLAIM_INSTRUCTION.encode()).hexdigest(),
        "grounding_guard_version": GROUNDING_GUARD_VERSION,
        "claim_limit": settings.max_claims,
        "matcher_version": MATCHER_VERSION,
        "matcher_threshold": MATCH_THRESHOLD,
        "groq_model": settings.groq_model,
        "conversational_context": "none; FEVERFact source title plus target sentence is answer_text",
    }


def ensure_matching_metadata(path: Path, expected: dict) -> None:
    if not path.exists():
        path.write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")
        return
    actual = json.loads(path.read_text(encoding="utf-8"))
    if actual != expected:
        raise ValueError(
            f"Resume metadata mismatch in {path}. Use a different label/output directory; do not mix runs."
        )


def validate_existing(rows: list[dict], records: list) -> None:
    allowed = {record.example_id for record in records}
    ids = [row.get("example_id") for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Predictions contain duplicate example IDs")
    unexpected = set(ids) - allowed
    if unexpected:
        raise ValueError(f"Predictions do not match the deterministic sample: {sorted(unexpected)[:3]}")


def pending_records(records: list, existing: list[dict]) -> list:
    completed = {row["example_id"] for row in existing if not row.get("provider_error")}
    return [record for record in records if record.example_id not in completed]


def load_accounting(path: Path, existing: list[dict]) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    has_history = bool(existing)
    accounting = {
        "accounting_version": 1,
        "historical_attempts_exact": not has_history,
        "historical_rows_before_accounting": len(existing),
        "historical_note": (
            "Existing rows predate durable accounting; historical request attempts were not reconstructed."
            if has_history
            else None
        ),
        "tracked_total_attempts": 0,
        "tracked_successful_requests": 0,
        "tracked_failed_requests": 0,
        "tracked_rate_limited_requests": 0,
        "tracked_retry_requests": 0,
    }
    return accounting


def ensure_accounting_fields(accounting: dict) -> None:
    for name in (
        "tracked_short_window_rate_limits",
        "tracked_token_window_rate_limits",
        "tracked_long_window_rate_limits",
        "tracked_unknown_rate_limits",
    ):
        accounting.setdefault(name, 0)
    accounting.setdefault("tracked_total_rate_limit_wait_seconds", 0.0)
    accounting.setdefault("tracked_total_tokens_consumed", 0)
    accounting.setdefault("tracked_token_usage_responses", 0)
    accounting.setdefault("tracked_mean_tokens_per_successful_request", None)
    accounting.setdefault("tracked_rolling_estimated_request_tokens", None)
    accounting.setdefault("tracked_sustainable_interval_seconds", None)
    accounting.setdefault("tracked_proactive_wait_count", 0)
    accounting.setdefault("tracked_proactive_wait_seconds", 0.0)
    accounting.setdefault("tracked_reactive_retry_wait_seconds", 0.0)
    accounting.setdefault("tracked_429_count", accounting["tracked_rate_limited_requests"])
    accounting.setdefault(
        "historical_token_usage_note",
        "Token usage before usage telemetry was introduced was not reconstructed.",
    )
    accounting.setdefault("latest_rate_limit_metadata", {})


def _number(value: str | None) -> float | None:
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def _duration_seconds(value: str | None) -> float | None:
    if not value:
        return None
    numeric = _number(value)
    if numeric is not None:
        return max(0.0, numeric)
    units = {"d": 86400, "h": 3600, "m": 60, "s": 1, "ms": 0.001}
    matches = re.findall(r"(\d+(?:\.\d+)?)(ms|[dhms])", value.casefold())
    if not matches or "".join(amount + unit for amount, unit in matches) != value.casefold():
        return None
    return sum(float(amount) * units[unit] for amount, unit in matches)


def classify_rate_limit(metadata: dict[str, str], estimated_request_tokens: float | None = None) -> str:
    remaining_requests = _number(metadata.get("x-ratelimit-remaining-requests"))
    limit_tokens = _number(metadata.get("x-ratelimit-limit-tokens"))
    remaining_tokens = _number(metadata.get("x-ratelimit-remaining-tokens"))
    reset_requests = _duration_seconds(metadata.get("x-ratelimit-reset-requests"))
    reset_tokens = _duration_seconds(metadata.get("x-ratelimit-reset-tokens"))
    token_pressure = (
        limit_tokens is not None
        and limit_tokens > 0
        and remaining_tokens is not None
        and remaining_tokens / limit_tokens <= TOKEN_PRESSURE_RATIO
    )
    if (
        estimated_request_tokens is not None
        and remaining_tokens is not None
        and remaining_tokens < estimated_request_tokens * TOKEN_SAFETY_FACTOR
    ):
        token_pressure = True
    if token_pressure and reset_tokens is not None:
        return (
            "TOKEN_WINDOW_PRESSURE"
            if reset_tokens <= MAX_TOTAL_RATE_LIMIT_WAIT_SECONDS
            else "TOKEN_LONG_WINDOW"
        )
    if (
        remaining_requests is not None
        and remaining_requests <= 0
        and (reset_requests is None or reset_requests > MAX_TOTAL_RATE_LIMIT_WAIT_SECONDS)
    ):
        return "REQUEST_LONG_WINDOW"
    retry_after = retry_after_seconds(metadata.get("retry-after"))
    short_reset = min(
        (value for value in (retry_after, reset_requests, reset_tokens) if value is not None),
        default=None,
    )
    if short_reset is not None and short_reset <= MAX_TOTAL_RATE_LIMIT_WAIT_SECONDS:
        return "TRANSIENT_SHORT_WINDOW"
    return "UNKNOWN_RATE_LIMIT"


def retry_delay(metadata: dict[str, str], category: str) -> float | None:
    if category in {"REQUEST_LONG_WINDOW", "TOKEN_LONG_WINDOW"}:
        return None
    delay = retry_after_seconds(metadata.get("retry-after"))
    if delay is None:
        resets = [
            value
            for value in (
                _duration_seconds(metadata.get("x-ratelimit-reset-requests")),
                _duration_seconds(metadata.get("x-ratelimit-reset-tokens")),
            )
            if value is not None
        ]
        delay = min(resets, default=DEFAULT_UNKNOWN_WAIT_SECONDS)
    return delay + WAIT_SAFETY_SECONDS


class TokenPacer:
    """Single-process benchmark pacing from authoritative Groq usage and quota headers."""

    def __init__(self, *, clock: Callable[[], float] = monotonic) -> None:
        self.clock = clock
        self.recent_tokens: deque[int] = deque(maxlen=TOKEN_ESTIMATE_WINDOW)
        self.headers: dict[str, str] = {}
        self.headers_observed_at: float | None = None
        self.last_request_started_at: float | None = None

    @property
    def estimate(self) -> float | None:
        return sum(self.recent_tokens) / len(self.recent_tokens) if self.recent_tokens else None

    @property
    def sustainable_interval(self) -> float | None:
        limit = _number(self.headers.get("x-ratelimit-limit-tokens"))
        if self.estimate is None or limit is None or limit <= 0:
            return None
        return 60 * self.estimate / limit * TOKEN_SAFETY_FACTOR

    def observe(self, events: list[dict]) -> None:
        now = self.clock()
        for event in events:
            headers = event.get("headers")
            if headers:
                self.headers = headers
                self.headers_observed_at = now
            usage = event.get("usage", {})
            total = usage.get("total_tokens")
            if event.get("status_code") == 200 and isinstance(total, int) and total >= 0:
                self.recent_tokens.append(total)

    def seed_usage(self, rows: list[dict]) -> None:
        for row in rows:
            for event in row.get("groq_response_rate_limit_metadata", []):
                usage = event.get("usage", {})
                total = usage.get("total_tokens")
                if event.get("status_code") == 200 and isinstance(total, int) and total >= 0:
                    self.recent_tokens.append(total)

    def delay_before_request(self) -> float:
        now = self.clock()
        interval_delay = 0.0
        if self.last_request_started_at is not None and self.sustainable_interval is not None:
            interval_delay = max(0.0, self.sustainable_interval - (now - self.last_request_started_at))

        capacity_delay = 0.0
        remaining = _number(self.headers.get("x-ratelimit-remaining-tokens"))
        reset = _duration_seconds(self.headers.get("x-ratelimit-reset-tokens"))
        if (
            self.estimate is not None
            and remaining is not None
            and remaining < self.estimate * TOKEN_SAFETY_FACTOR
            and reset is not None
            and reset <= MAX_TOTAL_RATE_LIMIT_WAIT_SECONDS
        ):
            elapsed = now - self.headers_observed_at if self.headers_observed_at is not None else 0.0
            reset_remaining = max(0.0, reset - elapsed)
            capacity_delay = reset_remaining + WAIT_SAFETY_SECONDS if reset_remaining else 0.0
        return min(max(interval_delay, capacity_delay), MAX_TOTAL_RATE_LIMIT_WAIT_SECONDS)

    def mark_request_started(self) -> None:
        self.last_request_started_at = self.clock()


async def evaluate_with_rate_limit_retry(
    models: RemoteModels,
    record,
    *,
    pacer: TokenPacer | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> dict:
    request_count = rate_limit_retries = 0
    proactive_wait_count = 0
    proactive_wait_seconds = reactive_wait_seconds = 0.0
    rate_limit_events = []
    capture_start = len(models.http.rate_limit_events)
    pacer = pacer or TokenPacer()
    for retry_index in range(MAX_RATE_LIMIT_RETRIES + 1):
        proactive_delay = pacer.delay_before_request()
        if proactive_delay:
            await sleep(proactive_delay)
            proactive_wait_count += 1
            proactive_wait_seconds += proactive_delay
        pacer.mark_request_started()
        response_start = len(models.http.rate_limit_events)
        row = await evaluate(models, record)
        response_events = models.http.rate_limit_events[response_start:]
        pacer.observe(response_events)
        request_count += int(row.get("request_count", 1))
        if row.get("provider_error") != "groq: rate_limited":
            break
        metadata = row.get("rate_limit_metadata", {})
        category = classify_rate_limit(metadata, pacer.estimate)
        event = {"category": category, "headers": metadata, "wait_seconds": 0.0}
        rate_limit_events.append(event)
        if retry_index >= MAX_RATE_LIMIT_RETRIES:
            break
        delay = retry_delay(metadata, category)
        if (
            delay is None
            or proactive_wait_seconds + reactive_wait_seconds + delay > MAX_TOTAL_RATE_LIMIT_WAIT_SECONDS
        ):
            event["wait_budget_exhausted"] = delay is not None
            break
        event["wait_seconds"] = delay
        await sleep(delay)
        reactive_wait_seconds += delay
        rate_limit_retries += 1
    row["request_count"] = request_count
    row["rate_limit_count"] = len(rate_limit_events)
    row["rate_limit_retry_count"] = rate_limit_retries
    response_events = models.http.rate_limit_events[capture_start:]
    usage_totals = [
        event["usage"]["total_tokens"]
        for event in response_events
        if event.get("status_code") == 200 and "total_tokens" in event.get("usage", {})
    ]
    row["total_tokens_consumed"] = sum(usage_totals)
    row["token_usage_response_count"] = len(usage_totals)
    row["rolling_estimated_request_tokens"] = pacer.estimate
    row["sustainable_interval_seconds"] = pacer.sustainable_interval
    row["proactive_wait_count"] = proactive_wait_count
    row["proactive_wait_seconds"] = round(proactive_wait_seconds, 3)
    row["reactive_retry_wait_seconds"] = round(reactive_wait_seconds, 3)
    row["rate_limit_wait_seconds"] = round(proactive_wait_seconds + reactive_wait_seconds, 3)
    row["rate_limit_events"] = rate_limit_events
    row["groq_response_rate_limit_metadata"] = response_events
    return row


def account_for_row(accounting: dict, row: dict) -> None:
    ensure_accounting_fields(accounting)
    attempts = max(1, int(row.get("request_count", 1)))
    success = int(not row.get("provider_error") and not row.get("extraction_failed"))
    accounting["tracked_total_attempts"] += attempts
    accounting["tracked_successful_requests"] += success
    accounting["tracked_failed_requests"] += attempts - success
    accounting["tracked_rate_limited_requests"] += int(
        row.get("rate_limit_count", row.get("provider_error") == "groq: rate_limited")
    )
    accounting["tracked_retry_requests"] += int(row.get("retry_count", 0)) + int(
        row.get("rate_limit_retry_count", 0)
    )
    categories = [event["category"] for event in row.get("rate_limit_events", [])]
    accounting["tracked_short_window_rate_limits"] += categories.count("TRANSIENT_SHORT_WINDOW")
    accounting["tracked_token_window_rate_limits"] += categories.count("TOKEN_WINDOW_PRESSURE")
    accounting["tracked_long_window_rate_limits"] += sum(
        category.endswith("LONG_WINDOW") for category in categories
    )
    accounting["tracked_unknown_rate_limits"] += categories.count("UNKNOWN_RATE_LIMIT")
    accounting["tracked_429_count"] += int(row.get("rate_limit_count", 0))
    accounting["tracked_total_tokens_consumed"] += int(row.get("total_tokens_consumed", 0))
    accounting["tracked_token_usage_responses"] += int(row.get("token_usage_response_count", 0))
    usage_count = accounting["tracked_token_usage_responses"]
    accounting["tracked_mean_tokens_per_successful_request"] = (
        accounting["tracked_total_tokens_consumed"] / usage_count if usage_count else None
    )
    accounting["tracked_rolling_estimated_request_tokens"] = row.get("rolling_estimated_request_tokens")
    accounting["tracked_sustainable_interval_seconds"] = row.get("sustainable_interval_seconds")
    accounting["tracked_proactive_wait_count"] += int(row.get("proactive_wait_count", 0))
    accounting["tracked_proactive_wait_seconds"] = round(
        accounting["tracked_proactive_wait_seconds"] + float(row.get("proactive_wait_seconds", 0)),
        3,
    )
    accounting["tracked_reactive_retry_wait_seconds"] = round(
        accounting["tracked_reactive_retry_wait_seconds"] + float(row.get("reactive_retry_wait_seconds", 0)),
        3,
    )
    accounting["tracked_total_rate_limit_wait_seconds"] = round(
        accounting["tracked_total_rate_limit_wait_seconds"] + float(row.get("rate_limit_wait_seconds", 0)),
        3,
    )
    if row.get("rate_limit_events"):
        accounting["latest_rate_limit_metadata"] = row["rate_limit_events"][-1]


async def run(args: argparse.Namespace) -> None:
    records = deterministic_sample(load_split(args.data), args.limit, args.seed)
    args.output.mkdir(parents=True, exist_ok=True)
    predictions = args.output / f"{args.label}_predictions.jsonl"
    if predictions.exists() and not (args.resume or args.summarize_only):
        raise FileExistsError(f"{predictions} exists; pass --resume or use a new output directory")
    existing = read_rows(predictions) if args.resume or args.summarize_only else []
    validate_existing(existing, records)
    settings = Settings(max_concurrency=args.concurrency)
    metadata_path = args.output / f"{args.label}_run_metadata.json"
    metadata = run_metadata(args, records, settings)
    if args.label == "baseline" and existing and not metadata_path.exists():
        metadata["extractor_prompt_version"] = "historical-untouched-baseline"
        metadata["extractor_prompt_sha256"] = None
    ensure_matching_metadata(metadata_path, metadata)
    accounting_path = args.output / f"{args.label}_request_accounting.json"
    accounting = load_accounting(accounting_path, existing)
    ensure_accounting_fields(accounting)
    accounting_path.write_text(json.dumps(accounting, indent=2) + "\n", encoding="utf-8")
    for row in existing:
        if row.get("provider_error"):
            continue
        predicted = [claim["text"] for claim in row["predicted_claims"]]
        row["matching"] = match_claims(row["gold_claims"], predicted)
        row["duplicate_indices"] = duplicate_indices(predicted)
        row["suspicious_warnings"] = suspicious_extraction(row["source_text"], row["predicted_claims"])
    if existing:
        write_rows(predictions, existing)
    pending = [] if args.summarize_only else pending_records(records, existing)
    if pending and metadata["extractor_prompt_sha256"] is None:
        raise ValueError("Cannot append current extractor output to the historical baseline run")
    limits = httpx.Limits(max_connections=args.concurrency, max_keepalive_connections=args.concurrency)
    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds, limits=limits) as client:
        models = RemoteModels(Transport(client, settings, capture_rate_limits=True), settings)
        pacer = TokenPacer()
        pacer.seed_usage(existing)
        semaphore = asyncio.Semaphore(args.concurrency)

        async def bounded(record):
            async with semaphore:
                return await evaluate_with_rate_limit_retry(models, record, pacer=pacer)

        for start in range(0, len(pending), args.concurrency):
            batch = await asyncio.gather(
                *(bounded(record) for record in pending[start : start + args.concurrency])
            )
            for row in batch:
                account_for_row(accounting, row)
                existing = [old for old in existing if old["example_id"] != row["example_id"]]
                existing.append(row)
            existing.sort(
                key=lambda row: next(
                    i for i, record in enumerate(records) if record.example_id == row["example_id"]
                )
            )
            write_rows(predictions, existing)
            accounting_path.write_text(json.dumps(accounting, indent=2) + "\n", encoding="utf-8")
            if any(row.get("provider_error") == "groq: rate_limited" for row in batch):
                break
    summary = {
        "dataset": "FEVERFact",
        "dataset_repository": "https://github.com/aic-factcheck/claim_extraction",
        "dataset_commit": "aa994ea19cad46698b3a3216e64eddc74e4c68a7",
        "dataset_license": "No license stated in the source repository; cached locally and not committed.",
        "split": args.data.stem,
        "sample_size": args.limit,
        "seed": args.seed,
        "groq_model": settings.groq_model,
        "row_recorded_request_count": sum(row.get("request_count", 0) for row in existing),
        "request_accounting": accounting,
        "rate_limit_retry_after_seconds": max(
            (row.get("retry_after_seconds") or 0 for row in existing), default=0
        ),
        **summarize(existing),
    }
    (args.output / f"{args.label}_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    asyncio.run(run(arguments()))
