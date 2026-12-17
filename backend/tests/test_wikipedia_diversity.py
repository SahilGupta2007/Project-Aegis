import httpx
import numpy as np
import pytest

from app.config import Settings
from app.evidence import WikipediaRetriever, leading_subject
from app.local_nli import LocalNLI
from app.pipeline import Pipeline
from app.providers import Transport
from app.schemas import Evidence, InspectRequest
from tests.test_primary_verifier import LocalOnlyModels

CLAIM = "The mitochondrion generates most of the cell's ATP through cellular respiration."


@pytest.mark.parametrize("subject_already_found", [False, True])
async def test_subject_lookup_preserves_exact_hit_and_deduplicates_titles(subject_already_found):
    assert leading_subject(CLAIM) == "mitochondrion"
    assert leading_subject("What about respiration?") == ""
    queries = []
    config = Settings(_env_file=None, wikimedia_user_agent="Aegis test (offline)")

    def handler(request):
        params = request.url.params
        assert request.headers["User-Agent"] == config.wikimedia_user_agent
        if "srsearch" in params:
            query = params["srsearch"]
            queries.append(query)
            subject = {"pageid": 4, "title": "Mitochondrion"}
            if query == "mitochondrion":
                hits = [{"pageid": 5, "title": "Cellular_respiration"}, subject]
            else:
                hits = [
                    {"pageid": 1, "title": "Cellular respiration"},
                    {"pageid": 5, "title": "Cellular_respiration"},
                    subject if subject_already_found else {"pageid": 2, "title": "ATP"},
                ]
            return httpx.Response(200, json={"query": {"search": hits}})
        ids = params["pageids"].split("|")
        assert ids == (["1", "4"] if subject_already_found else ["4", "1", "2"])
        assert params["exintro"] == "1" and params["exchars"] == "1200"
        return httpx.Response(200, json={"query": {"pages": [{"title": "Mitochondrion", "extract": CLAIM}]}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await WikipediaRetriever(Transport(client, config), subject_aware=True).retrieve(CLAIM)
    assert len(queries) == (1 if subject_already_found else 2)
    assert "cellular respiration" in queries[0]
    if not subject_already_found:
        assert queries[1] == "mitochondrion"
    assert result[0].title == "Mitochondrion"
    assert result[0].url == "https://en.wikipedia.org/wiki/Mitochondrion"


@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.parametrize("second_article", [False, True])
async def test_local_nli_receives_diverse_passages_or_backfills(monkeypatch, fallback, second_article):
    first = "The cellular respiration process generates most of the cell's ATP."
    second = "Cellular respiration generates ATP for most of the cell's activities."
    third = "The mitochondrion supplies ATP through respiration."
    candidates = [
        ("Cellular respiration", first, 0.9),
        ("Cellular respiration", second, 0.8),
        *([("Mitochondrion", third, 0.5)] if second_article else []),
    ]

    class Models(LocalOnlyModels):
        async def generate(self, prompt):
            generation, diagnostics = await super().generate(prompt)
            generation.answer = CLAIM
            generation.claims[0].text = CLAIM
            return generation, diagnostics

        async def embed(self, texts):
            if fallback:
                return await super().embed(texts)
            scores = {first: 1, second: 0.9, third: 0.6}
            return np.array([[scores.get(text, 1), 0] for text in texts])

    class Retriever:
        async def retrieve(self, claim):
            return [
                Evidence(
                    source_name="Wikipedia",
                    title=title,
                    url="https://en.wikipedia.org/wiki/" + title.replace(" ", "_"),
                    snippet=snippet,
                    retrieval_score=score,
                )
                for title, snippet, score in candidates
            ]

    expected = [first, third if second_article else second]

    async def predict(self, pairs, timeout):
        assert pairs == [(snippet, CLAIM) for snippet in expected]
        return [{"entailment_score": 0.01, "contradiction_score": 0.01, "neutral_score": 0.98} for _ in pairs]

    monkeypatch.setattr(LocalNLI, "predict_async", predict)
    config = Settings(_env_file=None, aegis_embedding_provider="cloudflare", max_evidence_per_claim=2)
    pipeline = Pipeline(Models(fail=fallback), Retriever(), config)
    try:
        response = await pipeline.inspect(InspectRequest(prompt="How does a cell generate ATP?"), "test")
    finally:
        pipeline.local_nli.model.close()
    assert [e.snippet for e in response.claims[0].evidence] == expected
    assert all(
        e.nli and e.ranking_method == ("lexical" if fallback else "embedding")
        for e in response.claims[0].evidence
    )
    assert response.claims[0].status == "INSUFFICIENT_EVIDENCE"
