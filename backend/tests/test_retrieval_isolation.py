from types import SimpleNamespace

import pytest

from app.config import Settings
from app.corrected_experimental_retrieval import CorrectedExtractWikipediaRetriever
from app.evidence import passages, search_query
from app.providers import ProviderError
from app.text import plain
from scripts.run_retrieval_isolation import STRATEGY, summaries


async def test_corrected_extract_uses_same_search_passages_and_four_valid_api_calls():
    claim = "Maya Stone discovered element X in 1901."
    calls = []
    article = "Maya Stone discovered element X in 1901.\nShe later studied another element."

    async def request(provider, method, url, **kwargs):
        assert provider == "wikipedia" and method == "GET"
        params = kwargs["params"]
        calls.append(params)
        if params.get("list") == "search":
            return {
                "query": {
                    "search": [
                        {"pageid": i, "title": title}
                        for i, title in enumerate(("Maya Stone", "Element X", "Other page"), start=1)
                    ]
                }
            }
        assert params["exlimit"] == 1
        assert "exchars" not in params and "exintro" not in params
        page_id = params["pageids"]
        return {
            "query": {
                "pages": [
                    {
                        "pageid": page_id,
                        "title": ("Maya Stone", "Element X", "Other page")[page_id - 1],
                        "extract": article
                        if page_id == 1
                        else "A separate article contains unrelated facts.",
                        "revisions": [{"revid": 42}],
                    }
                ]
            }
        }

    rows = await CorrectedExtractWikipediaRetriever(
        SimpleNamespace(settings=Settings(_env_file=None), json=request)
    ).retrieve(claim)
    assert len(calls) == 4 and calls[0]["srsearch"] == search_query(claim)
    assert [call["pageids"] for call in calls[1:]] == [1, 2, 3]
    assert {row.snippet for row in rows if row.title == "Maya Stone"} == set(
        passages(plain(article[:18000]), claim)
    )
    assert rows[0].url == "https://en.wikipedia.org/wiki/Maya_Stone"
    assert [row.title for row in rows if "unrelated facts" in row.snippet] == ["Element X"]


async def test_corrected_extract_preserves_provider_error_and_does_not_invent_evidence():
    async def request(_provider, _method, _url, **kwargs):
        if kwargs["params"].get("list") == "search":
            return {"query": {"search": [{"pageid": 1, "title": "Missing article"}]}}
        return {"query": {"pages": [{"title": "Missing article", "extract": ""}]}}

    retriever = CorrectedExtractWikipediaRetriever(
        SimpleNamespace(settings=Settings(_env_file=None), json=request)
    )
    assert await retriever.retrieve("An unestablished claim.") == []

    async def failure(*_args, **_kwargs):
        raise ProviderError("wikipedia", "rate_limited")

    with pytest.raises(ProviderError, match="rate_limited"):
        await CorrectedExtractWikipediaRetriever(
            SimpleNamespace(settings=Settings(_env_file=None), json=failure)
        ).retrieve("A claim.")


def test_isolation_summary_keeps_historical_strategies_separate():
    result = summaries({"cases": [], "references": {}}, [], [])
    assert result["held_out"] == {
        "baseline_original": None,
        STRATEGY: None,
        "candidate_v1_original": None,
    }
