import json
from types import SimpleNamespace

import pytest

import scripts.run_claim_extraction_benchmark as benchmark_runner
from benchmarks.claim_extraction.dataset import deterministic_sample, load_split
from benchmarks.claim_extraction.matcher import match_claims, similarity
from benchmarks.claim_extraction.metrics import duplicate_indices, summarize, suspicious_extraction
from scripts.run_claim_extraction_benchmark import (
    TOKEN_SAFETY_FACTOR,
    TokenPacer,
    account_for_row,
    classify_rate_limit,
    ensure_matching_metadata,
    evaluate_with_rate_limit_retry,
    pending_records,
    validate_existing,
)


def test_dataset_adapter_targets_annotated_sentence(tmp_path):
    path = tmp_path / "test.jsonl"
    path.write_text(
        json.dumps(
            {
                "source": "Tower",
                "sentence": "It opened in 1889.",
                "sentence_id": 4,
                "claims": ["The Tower opened in 1889."],
                "sentence_context": ["Tower", "It is in Paris.", "It opened in 1889."],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    records = load_split(path)
    assert records[0].text == "Tower\nIt opened in 1889."
    assert "Paris" not in records[0].text
    assert deterministic_sample(records, 1, 42) == deterministic_sample(records, 1, 42)


def test_one_to_one_matching_and_paraphrase_metrics():
    result = match_claims(
        ["The Eiffel Tower opened in 1889.", "The tower is in France."],
        ["In 1889, the Eiffel Tower opened."],
    )
    assert len(result["matches"]) == 1
    assert result["unmatched_gold_indices"] == [1]
    assert similarity("Tower opened in 1889", "The tower opened in 1889.")["score"] > 0.8


def test_duplicate_and_unsupported_extra_claim_diagnostics():
    source = "The Eiffel Tower opened in 1889."
    claims = [
        {"text": source},
        {"text": "In 1889, the Eiffel Tower opened."},
        {"text": "Gustave Eiffel designed the tower in 1887."},
    ]
    assert duplicate_indices([claim["text"] for claim in claims]) == [1]
    warnings = suspicious_extraction(source, claims)
    assert "claim_2:unsupported_number_or_date" in warnings
    assert "claim_2:unsupported_named_entity" in warnings


def test_structural_summary_definitions():
    row = {
        "gold_claim_count": 1,
        "predicted_claim_count": 2,
        "matching": {"matches": [{}]},
        "duplicate_indices": [1],
        "suspicious_warnings": ["warning"],
        "retry_count": 1,
        "structured_output_failures": 1,
        "provider_error": None,
    }
    result = summarize([row])
    assert result["claim_precision"] == 0.5
    assert result["claim_recall"] == 1
    assert result["over_extraction_rate"] == 1
    assert result["duplicate_rate"] == 0.5
    assert result["retry_rate"] == 1


def test_resume_metadata_mismatch_is_rejected(tmp_path):
    path = tmp_path / "metadata.json"
    ensure_matching_metadata(path, {"seed": 42, "sample_hash": "a"})
    with pytest.raises(ValueError, match="do not mix runs"):
        ensure_matching_metadata(path, {"seed": 7, "sample_hash": "b"})


def test_resume_rejects_rows_outside_sample():
    class Record:
        example_id = "expected"

    with pytest.raises(ValueError, match="deterministic sample"):
        validate_existing([{"example_id": "other"}], [Record()])


def test_request_accounting_tracks_success_failure_rate_limit_and_retry():
    accounting = {
        "tracked_total_attempts": 0,
        "tracked_successful_requests": 0,
        "tracked_failed_requests": 0,
        "tracked_rate_limited_requests": 0,
        "tracked_retry_requests": 0,
    }
    account_for_row(accounting, {"request_count": 2, "retry_count": 1})
    account_for_row(accounting, {"request_count": 1, "provider_error": "groq: rate_limited"})
    assert accounting["tracked_total_attempts"] == 3
    assert accounting["tracked_successful_requests"] == 1
    assert accounting["tracked_failed_requests"] == 2
    assert accounting["tracked_rate_limited_requests"] == 1
    assert accounting["tracked_retry_requests"] == 1
    assert accounting["tracked_total_tokens_consumed"] == 0
    assert accounting["tracked_mean_tokens_per_successful_request"] is None


def _row(error=None, metadata=None):
    return {
        "example_id": "example",
        "provider_error": error,
        "rate_limit_metadata": metadata or {},
        "request_count": 1,
        "retry_count": 0,
        "extraction_failed": False,
    }


def _success_event(total_tokens=None, headers=None):
    event = {"status_code": 200, "headers": headers or {}}
    if total_tokens is not None:
        event["usage"] = {"total_tokens": total_tokens}
    return event


def test_token_pacer_rolling_estimate_and_moving_window():
    pacer = TokenPacer(clock=lambda: 0)
    for tokens in range(100, 1000, 100):
        pacer.observe([_success_event(tokens)])
    assert list(pacer.recent_tokens) == list(range(200, 1000, 100))
    assert pacer.estimate == 550


def test_adequate_remaining_tokens_need_no_capacity_delay():
    pacer = TokenPacer(clock=lambda: 0)
    pacer.observe(
        [
            _success_event(
                1000,
                {
                    "x-ratelimit-limit-tokens": "8000",
                    "x-ratelimit-remaining-tokens": "2000",
                    "x-ratelimit-reset-tokens": "30s",
                },
            )
        ]
    )
    assert pacer.delay_before_request() == 0


def test_inadequate_remaining_tokens_wait_for_reset_with_safety_margin():
    pacer = TokenPacer(clock=lambda: 0)
    pacer.observe(
        [
            _success_event(
                1000,
                {
                    "x-ratelimit-limit-tokens": "8000",
                    "x-ratelimit-remaining-tokens": str(1000 * TOKEN_SAFETY_FACTOR - 1),
                    "x-ratelimit-reset-tokens": "20s",
                },
            )
        ]
    )
    assert pacer.delay_before_request() == 20.25


def test_sustainable_interval_uses_measured_usage_and_provider_limit():
    pacer = TokenPacer(clock=lambda: 0)
    pacer.mark_request_started()
    pacer.observe([_success_event(1000, {"x-ratelimit-limit-tokens": "8000"})])
    assert pacer.sustainable_interval == 60 * 1000 / 8000 * TOKEN_SAFETY_FACTOR
    assert pacer.delay_before_request() == pacer.sustainable_interval


def test_missing_usage_or_headers_does_not_invent_pacing_data():
    pacer = TokenPacer(clock=lambda: 0)
    pacer.observe([_success_event(headers={"x-ratelimit-limit-tokens": "8000"})])
    assert pacer.estimate is None
    assert pacer.delay_before_request() == 0
    no_headers = TokenPacer(clock=lambda: 0)
    no_headers.observe([_success_event(1000)])
    assert no_headers.estimate == 1000
    assert no_headers.sustainable_interval is None


async def _run_rows(monkeypatch, rows):
    calls = iter(rows)

    async def fake_evaluate(models, record):
        return next(calls).copy()

    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(benchmark_runner, "evaluate", fake_evaluate)
    models = SimpleNamespace(http=SimpleNamespace(rate_limit_events=[]))
    result = await evaluate_with_rate_limit_retry(models, SimpleNamespace(), sleep=fake_sleep)
    return result, sleeps


async def test_short_retry_after_waits_then_succeeds(monkeypatch):
    limited = _row("groq: rate_limited", {"retry-after": "1"})
    result, sleeps = await _run_rows(monkeypatch, [limited, _row()])
    assert sleeps == [1.25]
    assert result["provider_error"] is None
    assert result["request_count"] == 2
    assert result["rate_limit_retry_count"] == 1
    assert result["rate_limit_events"][0]["category"] == "TRANSIENT_SHORT_WINDOW"


async def test_long_bounded_retry_after_waits_then_succeeds(monkeypatch):
    limited = _row("groq: rate_limited", {"retry-after": "82"})
    result, sleeps = await _run_rows(monkeypatch, [limited, _row()])
    assert sleeps == [82.25]
    assert result["provider_error"] is None
    assert result["rate_limit_retry_count"] == 1


async def test_retry_after_stops_when_only_sixty_seconds_remain(monkeypatch):
    rows = [
        _row("groq: rate_limited", {"retry-after": "120"}),
        _row("groq: rate_limited", {"retry-after": "82"}),
    ]
    result, sleeps = await _run_rows(monkeypatch, rows)
    assert sleeps == [120.25]
    assert result["provider_error"] == "groq: rate_limited"
    assert result["rate_limit_retry_count"] == 1
    assert result["rate_limit_events"][-1]["wait_budget_exhausted"] is True


async def test_multiple_waits_within_cumulative_budget_succeed(monkeypatch):
    rows = [
        _row("groq: rate_limited", {"retry-after": "30"}),
        _row("groq: rate_limited", {"retry-after": "60"}),
        _row(),
    ]
    result, sleeps = await _run_rows(monkeypatch, rows)
    assert sleeps == [30.25, 60.25]
    assert result["provider_error"] is None
    assert result["rate_limit_retry_count"] == 2


async def test_proactive_pacing_and_reactive_429_fallback(monkeypatch):
    now = [0.0]
    pacer = TokenPacer(clock=lambda: now[0])
    low_capacity = {
        "retry-after": "1",
        "x-ratelimit-limit-tokens": "8000",
        "x-ratelimit-remaining-tokens": "500",
        "x-ratelimit-reset-tokens": "20s",
    }
    pacer.observe([_success_event(1000, low_capacity)])
    rows = iter([_row("groq: rate_limited", low_capacity), _row()])
    response_events = iter(
        [
            {"status_code": 429, "headers": low_capacity},
            _success_event(1000, {"x-ratelimit-limit-tokens": "8000"}),
        ]
    )
    models = SimpleNamespace(http=SimpleNamespace(rate_limit_events=[]))

    async def fake_evaluate(models, record):
        models.http.rate_limit_events.append(next(response_events))
        return next(rows).copy()

    async def fake_sleep(seconds):
        now[0] += seconds

    monkeypatch.setattr(benchmark_runner, "evaluate", fake_evaluate)
    result = await evaluate_with_rate_limit_retry(models, SimpleNamespace(), pacer=pacer, sleep=fake_sleep)
    assert result["provider_error"] is None
    assert result["proactive_wait_count"] == 2
    assert result["proactive_wait_seconds"] == 39.25
    assert result["reactive_retry_wait_seconds"] == 1.25
    assert result["total_tokens_consumed"] == 1000


async def test_three_rate_limit_retries_then_stops(monkeypatch):
    limited = _row("groq: rate_limited", {"retry-after": "1"})
    result, sleeps = await _run_rows(monkeypatch, [limited] * 4)
    assert result["provider_error"] == "groq: rate_limited"
    assert len(sleeps) == 3
    assert result["rate_limit_count"] == 4
    assert result["rate_limit_retry_count"] == 3


async def test_long_request_reset_does_not_retry(monkeypatch):
    limited = _row(
        "groq: rate_limited",
        {
            "retry-after": "1",
            "x-ratelimit-remaining-requests": "0",
            "x-ratelimit-reset-requests": "1h",
        },
    )
    result, sleeps = await _run_rows(monkeypatch, [limited])
    assert sleeps == []
    assert result["rate_limit_events"][0]["category"] == "REQUEST_LONG_WINDOW"


async def test_token_pressure_waits_sixteen_seconds_then_succeeds(monkeypatch):
    metadata = {
        "retry-after": "16",
        "x-ratelimit-remaining-requests": "978",
        "x-ratelimit-limit-tokens": "8000",
        "x-ratelimit-remaining-tokens": "225",
        "x-ratelimit-reset-tokens": "58.312s",
    }
    result, sleeps = await _run_rows(monkeypatch, [_row("groq: rate_limited", metadata), _row()])
    assert sleeps == [16.25]
    assert result["provider_error"] is None
    assert result["rate_limit_events"][0]["category"] == "TOKEN_WINDOW_PRESSURE"


async def test_repeated_subminute_token_pressure_is_bounded(monkeypatch):
    metadata = {
        "retry-after": "16",
        "x-ratelimit-limit-tokens": "8000",
        "x-ratelimit-remaining-tokens": "225",
        "x-ratelimit-reset-tokens": "58s",
    }
    limited = _row("groq: rate_limited", metadata)
    result, sleeps = await _run_rows(monkeypatch, [limited] * 4)
    assert result["provider_error"] == "groq: rate_limited"
    assert sleeps == [16.25, 16.25, 16.25]
    assert result["rate_limit_retry_count"] == 3


async def test_long_token_reset_stops_even_with_short_retry_after(monkeypatch):
    metadata = {
        "retry-after": "16",
        "x-ratelimit-limit-tokens": "8000",
        "x-ratelimit-remaining-tokens": "225",
        "x-ratelimit-reset-tokens": "5m",
    }
    result, sleeps = await _run_rows(monkeypatch, [_row("groq: rate_limited", metadata)])
    assert sleeps == []
    assert result["rate_limit_events"][0]["category"] == "TOKEN_LONG_WINDOW"


async def test_cumulative_wait_budget_stops_retries(monkeypatch):
    limited = _row("groq: rate_limited", {"retry-after": "70"})
    result, sleeps = await _run_rows(monkeypatch, [limited] * 3)
    assert sleeps == [70.25, 70.25]
    assert result["rate_limit_retry_count"] == 2
    assert result["rate_limit_events"][-1]["wait_budget_exhausted"] is True


@pytest.mark.parametrize("metadata", [{}, {"retry-after": "nonsense"}])
async def test_missing_or_malformed_retry_after_is_bounded(monkeypatch, metadata):
    limited = _row("groq: rate_limited", metadata)
    result, sleeps = await _run_rows(monkeypatch, [limited, _row()])
    assert sleeps == [1.25]
    assert result["provider_error"] is None
    assert result["rate_limit_events"][0]["category"] == "UNKNOWN_RATE_LIMIT"


def test_rate_limit_classifier_distinguishes_long_token_window():
    assert (
        classify_rate_limit(
            {
                "x-ratelimit-limit-tokens": "8000",
                "x-ratelimit-remaining-tokens": "0",
                "x-ratelimit-reset-tokens": "5m",
            }
        )
        == "TOKEN_LONG_WINDOW"
    )


def test_rate_limit_accounting_and_resume_preserve_completed_rows():
    accounting = {
        "tracked_total_attempts": 0,
        "tracked_successful_requests": 0,
        "tracked_failed_requests": 0,
        "tracked_rate_limited_requests": 0,
        "tracked_retry_requests": 0,
    }
    row = _row()
    row.update(
        {
            "request_count": 2,
            "rate_limit_count": 1,
            "rate_limit_retry_count": 1,
            "rate_limit_wait_seconds": 1.25,
            "total_tokens_consumed": 1200,
            "token_usage_response_count": 1,
            "rolling_estimated_request_tokens": 1200,
            "sustainable_interval_seconds": 11.25,
            "proactive_wait_count": 1,
            "proactive_wait_seconds": 10.0,
            "reactive_retry_wait_seconds": 1.25,
            "rate_limit_events": [
                {
                    "category": "TOKEN_WINDOW_PRESSURE",
                    "headers": {"retry-after": "1"},
                    "wait_seconds": 1.25,
                }
            ],
        }
    )
    account_for_row(accounting, row)
    assert accounting["tracked_total_attempts"] == 2
    assert accounting["tracked_rate_limited_requests"] == 1
    assert accounting["tracked_retry_requests"] == 1
    assert accounting["tracked_short_window_rate_limits"] == 0
    assert accounting["tracked_token_window_rate_limits"] == 1
    assert accounting["tracked_total_rate_limit_wait_seconds"] == 1.25
    assert accounting["tracked_total_tokens_consumed"] == 1200
    assert accounting["tracked_mean_tokens_per_successful_request"] == 1200
    assert accounting["tracked_rolling_estimated_request_tokens"] == 1200
    assert accounting["tracked_sustainable_interval_seconds"] == 11.25
    assert accounting["tracked_proactive_wait_count"] == 1
    assert accounting["tracked_proactive_wait_seconds"] == 10.0
    assert accounting["tracked_reactive_retry_wait_seconds"] == 1.25

    records = [SimpleNamespace(example_id="done"), SimpleNamespace(example_id="retry")]
    existing = [
        {"example_id": "done", "provider_error": None},
        {"example_id": "retry", "provider_error": "groq: rate_limited"},
    ]
    assert [record.example_id for record in pending_records(records, existing)] == ["retry"]
