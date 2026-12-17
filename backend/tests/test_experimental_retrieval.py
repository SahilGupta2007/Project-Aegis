import json
from collections import Counter
from types import SimpleNamespace

import httpx
import numpy as np
import pytest

from app.config import Settings
from app.evidence import WIKIPEDIA_API, WikipediaRetriever
from app.experimental_retrieval import (
    ExperimentalWikipediaRetriever,
    article_passages,
    entity_phrases,
    queries,
    select_evidence,
)
from app.local_nli_policy import EXPERIMENTAL_POLICY
from app.pipeline import Pipeline
from app.providers import ProviderError, RemoteModels, Transport
from app.schemas import Evidence, InspectRequest
from benchmarks.cache import BenchmarkCache
from benchmarks.retrieval_validation import RESULTS, CachedModels, CachedTransport, reference_marks, summarize
from scripts.run_retrieval_validation import cached_nli, freeze


def page(text, title="Maya Stone", **kwargs):
    return {"pageid": 12, "title": title, "extract": text, "revisions": [{"revid": 42}], **kwargs}


def evidence(text="Maya Stone discovered element X in 1901.", title="Maya Stone", score=0.8):
    return Evidence(source_name="Wikipedia", title=title, snippet=text, retrieval_score=score)


def test_deterministic_queries_preserve_entity_numbers_and_never_add_facts():
    claim = "Voyager 1 launched in 1977."
    assert entity_phrases(claim)[0] == "Voyager 1"
    assert queries(claim) == queries(claim)
    assert queries(claim)[1] == '"Voyager 1"'
    assert len(queries(claim)) == 2
    assert "1928" not in " ".join(queries("Alexander Fleming discovered penicillin."))


def test_passages_keep_exact_adjacent_context_dates_and_sections():
    text = "Maya Stone was a scientist.\nHis discovery of element X in 1901 was important.\n\n== Career ==\nDr. Stone moved to Rome in 1902."
    rows = article_passages(page(text), "Maya Stone discovered element X in 1901.")
    contextual = next(row for row in rows if "His discovery" in row.snippet)
    assert contextual.snippet.startswith("Maya Stone was a scientist.")
    for row in rows:
        assert row.snippet == text[row.source_start : row.source_end]
        assert row.revision_id == 42 and row.url.endswith("Maya_Stone")
        assert row.evidence_id
    assert any("Dr. Stone moved" in row.snippet for row in rows)
    assert any(row.section == "Career" for row in rows)
    assert rows == article_passages(page(text), "Maya Stone discovered element X in 1901.")


def test_no_sliced_sentence_or_duplicate_evidence():
    text = "Maya Stone was born in 1901.\nMaya Stone was born in 1901.\n" + "x" * 1500 + "."
    rows = article_passages(page(text), "Maya Stone was born in 1901.")
    assert len(rows) == 1
    assert all(len(row.snippet) <= 1100 for row in rows)


def test_wrong_subject_rejected_but_wrong_date_kept_for_contradiction():
    claim = "The Delta Tower opened in 1989."
    rows = [
        evidence("The Gamma Tower opened in 1989.", "Gamma Tower", 0.99),
        evidence("The Delta Tower opened in 1889.", "Delta Tower", 0.6),
    ]
    selected, diagnostics = select_evidence(claim, rows, 3)
    assert selected == [rows[1]]
    assert diagnostics[0]["reason"] == "subject_mismatch"
    assert diagnostics[1]["selected"]


def test_related_non_entailing_topic_is_not_enough():
    selected, diagnostics = select_evidence(
        "The Delta Tower opened in 1889.",
        [evidence("The Delta Tower receives many visitors.", "Delta Tower", 0.99)],
        3,
    )
    assert not selected and diagnostics[0]["reason"] == "relation_missing"


def test_relation_coverage_precedes_topic_similarity_and_compound_partial_rejects():
    rows = [evidence("Maya Stone lived in London.", score=0.99), evidence(score=0.6)]
    selected, _ = select_evidence("Maya Stone discovered element X in 1901.", rows, 3)
    assert selected == [rows[1]]
    selected, diagnostics = select_evidence(
        "Maya Stone discovered element X and signed a secret treaty.", rows, 3
    )
    assert not selected
    assert any(row["reason"] == "incomplete_compound_relation" for row in diagnostics)


async def test_search_order_redirect_disambiguation_and_bounded_calls():
    calls = []
    settings = Settings(_env_file=None)

    async def request(provider, method, url, **kwargs):
        assert url == WIKIPEDIA_API
        params = kwargs["params"]
        calls.append(params)
        if params.get("list") == "search":
            return {
                "query": {
                    "search": [
                        {"pageid": 1, "title": "Maya Stone bibliography"},
                        {"pageid": 2, "title": "Maya Stone"},
                    ]
                }
            }
        assert params["exlimit"] == 1 and "exchars" not in params
        if params["pageids"] == 2:
            return {
                "query": {
                    "redirects": [{"from": "Maya Stone", "to": "Maya Stone (scientist)"}],
                    "pages": [
                        page("Maya Stone discovered element X in 1901.", title="Maya Stone (scientist)")
                    ],
                }
            }
        return {"query": {"pages": [page("Ambiguous topic page.", pageprops={"disambiguation": ""})]}}

    retriever = ExperimentalWikipediaRetriever(SimpleNamespace(settings=settings, json=request))
    rows, trace = await retriever.retrieve("Maya Stone discovered element X in 1901.")
    assert len(calls) == 4 and calls[2]["pageids"] == 2
    assert len(rows) == 1 and rows[0].title == "Maya Stone (scientist)"
    assert trace["pages"][0]["redirects"] and trace["pages"][1]["disambiguation"]


async def test_empty_search_does_not_invent_pages_or_evidence():
    async def empty(*args, **kwargs):
        return {"query": {"search": []}}

    rows, trace = await ExperimentalWikipediaRetriever(
        SimpleNamespace(settings=Settings(_env_file=None), json=empty)
    ).retrieve("An unknown object exists.")
    assert rows == [] and trace["pages"] == []


async def test_cache_replays_public_responses_without_secrets_or_extra_calls(tmp_path):
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json={"query": {"search": []}})

    cache = BenchmarkCache(tmp_path / "cache.sqlite")
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        transport = CachedTransport(client, Settings(_env_file=None), cache)
        for _ in range(2):
            await transport.json(
                "wikipedia",
                "GET",
                WIKIPEDIA_API,
                params={"action": "query"},
                headers={"Authorization": "secret-fixture"},
            )
        assert len(requests) == 1 and transport.counts["wikipedia_cache_hits"] == 1
        assert "secret-fixture" not in json.dumps(transport.events)
        with pytest.raises(ProviderError, match="validation_provider_forbidden"):
            await transport.json("huggingface_nli", "POST", "https://example.invalid")
    cache.close()


async def test_cached_embeddings_match_model_pooling_and_preserve_order(tmp_path, monkeypatch):
    from app.providers import RemoteModels

    calls = []

    async def embed(self, texts):
        calls.append(texts)
        return np.tile(np.r_[1.0, np.zeros(383)], (len(texts), 1))

    monkeypatch.setattr(RemoteModels, "embed", embed)
    cache = BenchmarkCache(tmp_path / "cache.sqlite")
    settings = Settings(_env_file=None, aegis_embedding_provider="cloudflare")
    model = CachedModels(SimpleNamespace(cache=cache, counts=Counter()), settings)
    one = await model.embed(["one", "two"])
    two = await model.embed(["two", "one"])
    assert calls == [["one", "two"]] and one.shape == two.shape == (2, 384)
    model.settings = settings.model_copy(update={"cloudflare_embedding_pooling": "cls"})
    await model.embed(["one"])
    assert len(calls) == 2
    cache.close()


async def test_candidate_configuration_does_not_change_production_calls_or_verdict():
    from test_shadow import FakeModels, FakeRetriever

    results = []
    for strategy in ("baseline", "candidate_v1"):
        models = FakeModels()
        result = await Pipeline(
            models, FakeRetriever(), Settings(_env_file=None, aegis_experimental_retrieval_strategy=strategy)
        ).inspect(InspectRequest(prompt="When did the Eiffel Tower open?"), "same")
        results.append((result.verdict, result.claims, models.calls))
    assert results[0] == results[1]
    assert EXPERIMENTAL_POLICY.entailment == 0.60
    assert EXPERIMENTAL_POLICY.contradiction == 0.98
    assert EXPERIMENTAL_POLICY.lexical_relevance == 0.30


def test_frozen_cases_labels_sources_splits_and_resume_protocol(tmp_path):
    dataset = json.loads((RESULTS / "validation_cases.json").read_text(encoding="utf-8"))
    cases = dataset["cases"]
    assert len(cases) == len({case["id"] for case in cases}) == 36
    assert sum("question" in case for case in cases) == 5
    held = [case for case in cases if case["split"] == "held_out"]
    assert len(held) == 27
    for label in ("SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"):
        assert sum(case["label"] == label for case in held) == 9
    assert all(dataset["references"][case["family"]]["url"].startswith("https://") for case in cases)
    path = tmp_path / "protocol.json"
    freeze(path, {"case_ids": [case["id"] for case in cases]})
    previous = path.read_bytes()
    freeze(path, {"case_ids": [case["id"] for case in cases]})
    assert path.read_bytes() == previous
    with pytest.raises(SystemExit, match="Frozen protocol mismatch"):
        freeze(path, {"case_ids": []})
    assert path.read_bytes() == previous


def test_reference_matching_does_not_use_nli_predictions():
    case = {"claim": "The Delta Tower opened in 1989.", "label": "CONTRADICTED"}
    reference = {"titles": ["Delta Tower"], "patterns": [["open", "1889"]]}
    passage = {"title": "Delta Tower", "snippet": "The Delta Tower opened in 1889."}
    assert reference_marks(case, reference, [passage])[0]["decisive_reference_proxy"]
    assert summarize([], {"cases": [], "references": {}}) == {"development": {}, "held_out": {}, "all": {}}


async def test_live_candidate_reuses_cloudflare_and_local_policy_without_hf(monkeypatch):
    from test_local_nli_live import Models, signal

    from app.local_nli_experiment import LocalNLIExperiment
    from app.local_nli_live import LocalNLILiveInspection

    requests = []

    def respond(request):
        requests.append(request)
        if request.url.host == "en.wikipedia.org":
            if request.url.params.get("list") == "search":
                return httpx.Response(
                    200, json={"query": {"search": [{"pageid": 12, "title": "Eiffel Tower"}]}}
                )
            return httpx.Response(
                200,
                json={"query": {"pages": [page("The Eiffel Tower opened in 1889.", title="Eiffel Tower")]}},
            )
        assert request.url.host == "api.cloudflare.com"
        body = json.loads(request.content)
        assert body["pooling"] == "mean"
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {"data": [np.r_[1.0, np.zeros(383)].tolist() for _ in body["text"]]},
            },
        )

    settings = Settings(
        _env_file=None,
        aegis_embedding_provider="cloudflare",
        cloudflare_account_id="a" * 32,
        cloudflare_api_token="fixture",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        transport = Transport(client, settings)
        models = RemoteModels(transport, settings)
        monkeypatch.setattr(models, "generate", Models().generate)
        experiment = LocalNLIExperiment(settings)

        async def predict(pairs, timeout):
            assert pairs == [("The Eiffel Tower opened in 1889.", "The Eiffel Tower opened in 1889.")]
            return [signal("support")]

        monkeypatch.setattr(experiment.model, "predict_async", predict)
        try:
            result = await LocalNLILiveInspection(
                experiment, Pipeline(models, WikipediaRetriever(transport), settings)
            ).inspect("Question?", "id", "candidate_v1")
            assert result["claims"][0]["experimental_status"] == "SUPPORTED"
            assert result["claims"][0]["evidence"][0]["evidence_id"]
            assert not result["production_decision_authority"]
            assert len([r for r in requests if r.url.host == "api.cloudflare.com"]) == 1
            assert len([r for r in requests if r.url.host == "en.wikipedia.org"]) <= 4
        finally:
            experiment.model.close()


async def test_rate_limit_is_recorded_without_looping_or_caching_failure(tmp_path):
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(429, headers={"Retry-After": "82"}, json={"error": "limit"})

    cache = BenchmarkCache(tmp_path / "cache.sqlite")
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        transport = CachedTransport(client, Settings(_env_file=None), cache)
        with pytest.raises(ProviderError) as failure:
            await transport.json("wikipedia", "GET", WIKIPEDIA_API, params={"action": "query"})
        assert failure.value.retry_after_seconds == 82
        assert len(requests) == 1
        assert transport.events[0]["error"] == "rate_limited"
        assert cache.connection.execute("SELECT count(*) FROM entries").fetchone()[0] == 0
    cache.close()


async def test_nli_replay_keeps_pair_order_and_has_no_repeated_inference(tmp_path):
    from test_local_nli_live import signal

    seen = []

    async def predict(pairs, timeout):
        seen.extend(pairs)
        return [signal("support")]

    experiment = SimpleNamespace(model=SimpleNamespace(predict_async=predict, max_length=256))
    counts = Counter()
    cache = BenchmarkCache(tmp_path / "cache.sqlite")
    cached_nli(experiment, cache, counts)
    for _ in range(2):
        output = await experiment.model.predict_async([("source evidence", "claim")], 20)
        assert output[0]["entailment_score"] == 0.99
    assert seen == [("source evidence", "claim")]
    assert counts == {"local_nli_pairs": 1, "local_nli_cache_hits": 1}
    assert output[0]["inference_ms"] == 0
    cache.close()


def test_verification_metric_denominators_and_retrieval_proxies():
    cases = [
        {
            "id": "a",
            "split": "held_out",
            "family": "test",
            "label": "SUPPORTED",
            "claim": "Maya Stone discovered element X in 1901.",
        },
        {
            "id": "b",
            "split": "held_out",
            "family": "test",
            "label": "CONTRADICTED",
            "claim": "Maya Stone discovered element X in 1902.",
        },
    ]
    dataset = {"cases": cases, "references": {"test": {"titles": ["Maya Stone"], "patterns": [["1901"]]}}}
    rows = []
    for case, predicted in zip(cases, ("CONTRADICTED", "SUPPORTED"), strict=True):
        source = evidence().model_dump()
        rows.append(
            {
                "id": case["id"],
                "strategy": "baseline",
                "accounting": {},
                "result": {
                    "latency_ms": {
                        name: 1 for name in ("wikipedia", "cloudflare", "onnx_inference", "total")
                    },
                    "claims": [
                        {
                            "experimental_status": predicted,
                            "evidence": [source],
                            "retrieval_diagnostics": {
                                "candidate_count": 1,
                                "candidates": [source],
                                "search_results": [{"titles": ["Maya Stone"]}],
                            },
                        }
                    ],
                },
            }
        )
    result = summarize(rows, dataset)["held_out"]["baseline"]
    assert result["verification"]["false_contradiction_rate"] == 1
    assert result["verification"]["false_support_rate"] == 1
    assert result["verification"]["incorrect_pass_equivalent_count"] == 1
    assert result["retrieval"]["decisive_reference_hit_at_3_count"] == 2
    assert result["retrieval"]["exhaustive_evidence_recall_at_3"] is None
