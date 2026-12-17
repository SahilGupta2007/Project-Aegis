"""Public-case replay cache and accounting, separate from production request handling."""

import asyncio
import hashlib
import json
import re
import statistics
from collections import Counter
from pathlib import Path
from time import monotonic, perf_counter

import numpy as np

from app.evidence import WIKIPEDIA_API
from app.providers import ProviderError, RemoteModels, Transport
from app.text import overlap
from benchmarks.cache import BenchmarkCache
from benchmarks.local_nli import score

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "benchmark_results/retrieval_improvement"
CACHE = ROOT / ".benchmark_data/retrieval_improvement.sqlite"
ORIGINAL_CLAIMS = (
    "The Eiffel Tower opened in 1889.",
    "Alexander Fleming discovered penicillin in 1928.",
    "No human has walked on Mars.",
    "World War II ended in 1945.",
    "Jane Austen wrote Pride and Prejudice.",
)


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


class CachedTransport(Transport):
    def __init__(self, client, settings, cache: BenchmarkCache):
        super().__init__(client, settings)
        self.cache, self.events = cache, []
        self.counts = Counter()
        self.next_wikipedia = 0.0

    async def json(self, provider, method, url, **kwargs):
        if provider not in {"wikipedia", "cloudflare_embeddings", "groq"}:
            raise ProviderError(provider, "validation_provider_forbidden")
        key = digest([method, url, kwargs.get("params")]) if provider == "wikipedia" else None
        if provider == "wikipedia" and url != WIKIPEDIA_API:
            raise ProviderError(provider, "untrusted_endpoint")
        cached = self.cache.get(key) if key else None
        event = {"provider": provider, "params": kwargs.get("params"), "cache_hit": cached is not None}
        if cached is not None:
            self.counts[f"{provider}_cache_hits"] += 1
            self.events.append(event)
            return cached
        if provider == "wikipedia":
            await asyncio.sleep(max(0.0, self.next_wikipedia - monotonic()))
            self.next_wikipedia = monotonic() + 0.25
        self.counts[f"{provider}_requests"] += 1
        started = perf_counter()
        try:
            result = await super().json(provider, method, url, **kwargs)
        except ProviderError as exc:
            event.update(
                error=exc.code,
                retry_after_seconds=exc.retry_after_seconds,
                rate_limit_metadata=exc.rate_limit_metadata,
            )
            self.counts[f"{provider}_{exc.code}"] += 1
            raise
        else:
            if key:
                self.cache.put(key, "wikipedia_response", result)
            return result
        finally:
            event["latency_ms"] = (perf_counter() - started) * 1000
            self.events.append(event)


class CachedModels(RemoteModels):
    async def embed(self, texts):
        if self.settings.aegis_embedding_provider != "cloudflare":
            raise ProviderError("cloudflare_embeddings", "validation_requires_cloudflare")
        keys = {
            text: digest(
                [
                    "embedding",
                    self.settings.cloudflare_embedding_model,
                    self.settings.cloudflare_embedding_pooling,
                    text,
                ]
            )
            for text in texts
        }
        values = {text: self.http.cache.get(key) for text, key in keys.items()}
        missing = [text for text, value in values.items() if value is None]
        self.http.counts["embedding_text_cache_hits"] += len(texts) - len(missing)
        if missing:
            vectors = await super().embed(missing)
            for text, vector in zip(missing, vectors, strict=True):
                values[text] = vector.tolist()
                self.http.cache.put(keys[text], "cloudflare_normalized_embedding", values[text])
        result = np.asarray([values[text] for text in texts], dtype=np.float32)
        if result.shape != (len(texts), 384) or not np.isfinite(result).all():
            raise ProviderError("cloudflare_embeddings", "invalid_cached_vectors")
        return result


def reference_marks(case, reference, passages):
    marks = []
    for passage in passages:
        correct_page = passage.get("title", "").casefold() in {
            title.casefold() for title in reference["titles"]
        }
        text = passage.get("snippet", "")
        decisive = (
            correct_page
            and case["label"] != "INSUFFICIENT_EVIDENCE"
            and any(
                all(re.search(pattern, text + " " + passage.get("title", ""), re.I) for pattern in group)
                for group in reference["patterns"]
            )
        )
        marks.append(
            {
                "reference_page": correct_page,
                "topic_relevance_proxy": correct_page and overlap(case["claim"], text) >= 0.3,
                "decisive_reference_proxy": bool(decisive),
            }
        )
    return marks


def summarize(rows, dataset):
    cases = {case["id"]: case for case in dataset["cases"]}
    result = {}
    for split in ("development", "held_out", "all"):
        result[split] = {}
        for strategy in ("baseline", "candidate_v1"):
            selected_rows = [
                row
                for row in rows
                if row["strategy"] == strategy and (split == "all" or cases[row["id"]]["split"] == split)
            ]
            if not selected_rows:
                continue
            classification_rows, marks, source_marks, counts, failures = [], [], [], [], Counter()
            relevant, decisive, available, article_hits = 0, 0, 0, 0
            rank_only = 0
            latencies = {phase: [] for phase in ("wikipedia", "cloudflare", "onnx_inference", "total")}
            accounting = Counter()
            for row in selected_rows:
                case = cases[row["id"]]
                reference = dataset["references"][case["family"]]
                claim = row["result"]["claims"][0]
                trace = claim["retrieval_diagnostics"]
                annotations = reference_marks(case, reference, claim["evidence"])
                pool = reference_marks(case, reference, trace["candidates"])
                marks.extend(annotations)
                source_marks.extend(pool)
                relevant += any(mark["topic_relevance_proxy"] for mark in annotations)
                decisive += any(mark["decisive_reference_proxy"] for mark in annotations)
                available += any(mark["decisive_reference_proxy"] for mark in pool)
                searched = [title for search in trace.get("search_results", []) for title in search["titles"]]
                article_hits += any(
                    title.casefold() in {t.casefold() for t in reference["titles"]} for title in searched
                )
                counts.append(trace["candidate_count"])
                predicted = claim["experimental_status"]
                classification_rows.append({"gold_label": case["label"], "predicted_label": predicted})
                if predicted != case["label"]:
                    failures[
                        "unsupported_decisive_prediction"
                        if case["label"] == "INSUFFICIENT_EVIDENCE"
                        else "nli_or_policy_after_reference_match"
                        if any(m["decisive_reference_proxy"] for m in annotations)
                        else "selection_gap_proxy"
                        if any(m["decisive_reference_proxy"] for m in pool)
                        else "retrieval_gap_proxy"
                    ] += 1
                if strategy == "baseline":
                    from app.experimental_retrieval import select_evidence
                    from app.schemas import Evidence

                    replay_pool = [
                        Evidence.model_validate(
                            {key: value for key, value in e.items() if key in Evidence.model_fields}
                        )
                        for e in trace["candidates"]
                    ]
                    chosen, _ = select_evidence(case["claim"], replay_pool, 3)
                    rank_only += any(
                        m["decisive_reference_proxy"]
                        for m in reference_marks(case, reference, [e.model_dump() for e in chosen])
                    )
                accounting.update(row["accounting"])
                for phase in latencies:
                    latencies[phase].append(row["result"]["latency_ms"][phase])
            eligible = sum(cases[row["id"]]["label"] != "INSUFFICIENT_EVIDENCE" for row in selected_rows)
            classification_result = score(classification_rows)
            classification_result.update(
                incorrect_pass_equivalent_count=sum(
                    r["predicted_label"] == "SUPPORTED" and r["gold_label"] != "SUPPORTED"
                    for r in classification_rows
                ),
                incorrect_block_equivalent_count=sum(
                    r["predicted_label"] == "CONTRADICTED" and r["gold_label"] != "CONTRADICTED"
                    for r in classification_rows
                ),
            )
            result[split][strategy] = {
                "completed": len(selected_rows),
                "verification": classification_result,
                "retrieval": {
                    "reference_topic_found_at_3_count": relevant,
                    "decisive_reference_hit_at_3_count": decisive,
                    "decisive_reference_hit_at_3_rate": decisive / eligible if eligible else None,
                    "decisive_reference_in_candidate_pool_count": available,
                    "correct_reference_article_in_search_count": article_hits,
                    "reference_article_precision_at_3_proxy": sum(m["reference_page"] for m in marks)
                    / len(marks)
                    if marks
                    else None,
                    "topic_precision_at_3_proxy": sum(m["topic_relevance_proxy"] for m in marks) / len(marks)
                    if marks
                    else None,
                    "wrong_reference_article_selected_count": sum(not m["reference_page"] for m in marks),
                    "median_candidate_passages": statistics.median(counts),
                    "same_baseline_pool_candidate_rank_decisive_hits": rank_only
                    if strategy == "baseline"
                    else None,
                    "semantic_evidence_precision_at_3": None,
                    "exhaustive_evidence_recall_at_3": None,
                    "metric_limit": "Reference regex/title proxies, not exhaustive semantic evidence annotations. Null metrics require passage review.",
                },
                "failure_stage_proxies": dict(failures),
                "accounting": dict(accounting),
                "latency_ms": {
                    phase: {
                        "p50": float(np.percentile(values, 50)),
                        "p90": float(np.percentile(values, 90)),
                        "p95": float(np.percentile(values, 95)),
                    }
                    for phase, values in latencies.items()
                },
            }
    return result
