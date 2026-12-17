import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.local_nli import LocalNLIError
from app.local_nli_experiment import LocalNLIExperiment
from app.local_nli_live import LocalNLILiveInspection
from app.main import create_app
from app.pipeline import Pipeline
from app.providers import ExtractionDiagnostics, ProviderError
from app.schemas import AtomicClaim, Evidence, Generation


def configured(**changes):
    values = {
        "groq_api_key": "",
        "hf_token": "",
        "aegis_embedding_provider": "cloudflare",
        "aegis_local_nli_enabled": True,
        **changes,
    }
    return Settings(_env_file=None, **values)


class Models:
    verification_mode = "binary_entailment"

    def __init__(self, answer="The Eiffel Tower opened in 1889.", error=None):
        self.answer, self.error = answer, error
        self.calls = {"generate": 0, "embed": 0, "verify": 0}

    async def generate(self, prompt):
        self.calls["generate"] += 1
        return Generation(
            answer=self.answer,
            claims=[
                AtomicClaim(
                    text=self.answer,
                    verifiable=True,
                    claim_type="factual",
                    source_sentence_index=0,
                    source_quote="1889",
                    contextualized=False,
                )
            ],
        ), ExtractionDiagnostics()

    async def embed(self, texts):
        self.calls["embed"] += 1
        if self.error:
            raise ProviderError("cloudflare_embeddings", self.error)
        return np.tile([1.0, 0.0], (len(texts), 1))

    async def verify(self, premise, claim):
        self.calls["verify"] += 1
        raise AssertionError("Experimental path must never call HF BART")


class Retriever:
    def __init__(self, snippets=None, error=None):
        self.snippets = snippets if snippets is not None else ["The Eiffel Tower opened in 1889."]
        self.error = error

    async def retrieve(self, claim):
        if self.error:
            raise ProviderError("wikipedia", self.error)
        return [
            Evidence(
                source_name="Wikipedia",
                title="Eiffel Tower",
                url="https://en.wikipedia.org/wiki/Eiffel_Tower",
                snippet=s,
            )
            for s in self.snippets
        ]


def signal(kind):
    return {
        "entailment_score": 0.99 if kind == "support" else 0.005,
        "contradiction_score": 0.99 if kind == "contradiction" else 0.005,
        "neutral_score": 0.99 if kind == "neutral" else 0.005,
        "predicted_nli_class": {
            "support": "SUPPORTED",
            "contradiction": "CONTRADICTED",
            "neutral": "INSUFFICIENT_EVIDENCE",
        }[kind],
        "score_is_calibrated": False,
        "tokenization_ms": 1.0,
        "inference_ms": 2.0,
    }


@pytest.fixture
def live(monkeypatch):
    settings = configured()
    models = Models()
    retriever = Retriever()
    pipeline = Pipeline(models, retriever, settings)
    experiment = LocalNLIExperiment(settings)

    async def predict(pairs, timeout):
        assert all(claim == models.answer for _, claim in pairs)
        return [signal("support") for _ in pairs]

    monkeypatch.setattr(experiment.model, "predict_async", predict)
    yield LocalNLILiveInspection(experiment, pipeline), models, retriever, experiment
    experiment.model.close()


async def test_live_uses_real_path_signals_without_bart_and_keeps_provenance(live):
    runner, models, _, _ = live
    result = await runner.inspect("When did the Eiffel Tower open?", "id")
    claim = result["claims"][0]
    assert claim["experimental_status"] == "SUPPORTED"
    assert claim["evidence"][0]["url"] == "https://en.wikipedia.org/wiki/Eiffel_Tower"
    assert claim["evidence"][0]["local_nli"]["entailment_score"] == 0.99
    assert result["embedding_status"] == "healthy"
    assert result["production_decision_authority"] is False
    assert result["latency_ms"]["tokenization"] == 1.0
    assert models.calls == {"generate": 1, "embed": 1, "verify": 0}


@pytest.mark.xfail(
    strict=True,
    reason="Baseline relevance admits a high NLI score for an exposition year without opening-date evidence",
)
async def test_temporal_association_does_not_support_opening_date(live, monkeypatch):
    runner, models, retriever, experiment = live
    models.answer = "The Delta Tower was opened in 1889."
    retriever.snippets = ["The Delta Tower was built for the 1889 Universal Exposition."]

    async def predict(pairs, timeout):
        return [{**signal("support"), "entailment_score": 0.842, "neutral_score": 0.153}]

    monkeypatch.setattr(experiment.model, "predict_async", predict)
    result = await runner.inspect("When was the Delta Tower opened?", "temporal-association")
    assert result["claims"][0]["experimental_status"] == "INSUFFICIENT_EVIDENCE"


@pytest.mark.xfail(strict=True, reason="Completion year alone does not establish opening year")
async def test_completed_in_does_not_support_opened_in(live, monkeypatch):
    runner, models, retriever, experiment = live
    models.answer = "The Delta Tower opened in 1889."
    retriever.snippets = ["The Delta Tower was completed in 1889."]

    async def predict(pairs, timeout):
        return [signal("support")]

    monkeypatch.setattr(experiment.model, "predict_async", predict)
    result = await runner.inspect("When was the Delta Tower opened?", "completed-year")
    assert result["claims"][0]["experimental_status"] == "INSUFFICIENT_EVIDENCE"


async def test_authorship_paraphrase_can_support(live):
    runner, models, retriever, _ = live
    models.answer = "Jane Austen wrote Pride and Prejudice."
    retriever.snippets = ["Pride and Prejudice is a novel by Jane Austen."]
    result = await runner.inspect("Who wrote Pride and Prejudice?", "authorship-paraphrase")
    assert result["claims"][0]["experimental_status"] == "SUPPORTED"


@pytest.mark.xfail(strict=True, reason="Shared subject and country mention do not align the capital relation")
async def test_state_capital_does_not_support_national_capital(live, monkeypatch):
    runner, models, retriever, experiment = live
    models.answer = "Sydney is the capital of Australia."
    retriever.snippets = ["Sydney is the capital of New South Wales and a city in Australia."]

    async def predict(pairs, timeout):
        return [signal("support")]

    monkeypatch.setattr(experiment.model, "predict_async", predict)
    result = await runner.inspect("What is the capital of Australia?", "capital-argument")
    assert result["claims"][0]["experimental_status"] == "INSUFFICIENT_EVIDENCE"


@pytest.mark.parametrize(
    "snippets,error,reason", [([], None, "no_evidence"), (None, "http_403", "no_evidence")]
)
async def test_missing_or_failed_retrieval_abstains(live, snippets, error, reason):
    runner, models, retriever, _ = live
    retriever.snippets, retriever.error = snippets, error
    result = await runner.inspect("Question?", "id")
    assert result["claims"][0]["reason"] == reason
    assert result["claims"][0]["experimental_status"] == "INSUFFICIENT_EVIDENCE"
    assert models.calls["embed"] == models.calls["verify"] == 0
    if error:
        assert result["provider_failures"] == ["wikipedia: http_403"]


async def test_embedding_failure_cannot_use_lexical_fallback(live):
    runner, models, _, _ = live
    models.error = "http_429"
    result = await runner.inspect("Question?", "id")
    assert result["claims"][0]["reason"] == "embedding_unavailable"
    assert result["claims"][0]["evidence"][0]["url"]
    assert result["embedding_status"] == "degraded"
    assert models.calls["verify"] == 0


async def test_conflicting_evidence_cannot_block(live, monkeypatch):
    runner, _, retriever, experiment = live
    retriever.snippets = ["The Eiffel Tower opened in 1889.", "The Eiffel Tower opened in 1989."]

    async def predict(pairs, timeout):
        return [signal("contradiction" if "1989" in pairs[0][0] else "support")]

    monkeypatch.setattr(experiment.model, "predict_async", predict)
    result = await runner.inspect("Question?", "id")
    assert result["claims"][0]["experimental_status"] == "INSUFFICIENT_EVIDENCE"
    assert result["claims"][0]["reason"] == "conflicting_evidence"


@pytest.mark.parametrize(
    "snippet",
    [
        "The tower may have opened in 1889.",
        "If the tower opened in 1889, it was old in 1989.",
        "The Eiffel Tower's proposed opening would be in 1889.",
    ],
)
async def test_hedged_or_conditional_evidence_abstains(live, snippet):
    runner, _, retriever, _ = live
    retriever.snippets = [snippet]
    result = await runner.inspect("Question?", "id")
    assert result["claims"][0]["reason"] == "hedged_or_conditional_source"
    assert result["claims"][0]["experimental_status"] == "INSUFFICIENT_EVIDENCE"


async def test_calendar_month_may_is_not_a_hedge(live):
    runner, models, retriever, _ = live
    models.answer = "World War II ended in 1945."
    retriever.snippets = ["World War II ended in Europe in May 1945."]
    result = await runner.inspect("Question?", "id")
    assert result["claims"][0]["experimental_status"] == "SUPPORTED"


async def test_proposed_mars_evidence_cannot_create_false_experimental_contradiction(live, monkeypatch):
    runner, models, retriever, experiment = live
    models.answer = "No human has walked on Mars."
    retriever.snippets = [
        "The colonization of Mars is the proposed process of establishing permanent human settlements on Mars."
    ]

    async def predict(pairs, timeout):
        return [signal("contradiction")]

    monkeypatch.setattr(experiment.model, "predict_async", predict)
    result = await runner.inspect("Has a human walked on Mars?", "id")
    assert result["claims"][0]["experimental_status"] == "INSUFFICIENT_EVIDENCE"
    assert result["claims"][0]["reason"] == "hedged_or_conditional_source"


@pytest.mark.parametrize("error", ["input_too_long_no_truncation", "inference_failed"])
async def test_onnx_failure_degrades_without_prediction(live, monkeypatch, error):
    runner, _, _, experiment = live

    async def fail(*args):
        raise LocalNLIError(error)

    monkeypatch.setattr(experiment.model, "predict_async", fail)
    result = await runner.inspect("Question?", "id")
    assert result["claims"][0]["experimental_status"] == "INSUFFICIENT_EVIDENCE"
    assert result["claims"][0]["reason"] == "incomplete_inference"
    assert result["provider_failures"] == [f"local_nli: {error}"]


async def test_predefined_claim_skips_groq_and_bart(live):
    runner, models, _, _ = live
    result = await runner.inspect_predefined_claim(models.answer, "fixed")
    assert result["claims"][0]["experimental_status"] == "SUPPORTED"
    assert models.calls == {"generate": 0, "embed": 1, "verify": 0}


async def test_model_loading_latency_is_not_repeated_on_warm_requests(live):
    runner, _, _, experiment = live
    experiment.model.load_ms = 40.0
    result = await runner.inspect("Question?", "id")
    assert result["latency_ms"]["model_loading"] == 0.0


async def test_neutral_evidence_does_not_create_support(live, monkeypatch):
    runner, _, _, experiment = live

    async def predict(pairs, timeout):
        return [signal("neutral")]

    monkeypatch.setattr(experiment.model, "predict_async", predict)
    result = await runner.inspect("Question?", "id")
    assert result["claims"][0]["experimental_status"] == "INSUFFICIENT_EVIDENCE"


async def test_extraction_warning_overrides_apparent_support(live, monkeypatch):
    runner, models, _, _ = live

    async def unsafe_generate(prompt):
        generation, _ = await Models.generate(models, prompt)
        return generation, ExtractionDiagnostics(grounding_warning=True)

    monkeypatch.setattr(models, "generate", unsafe_generate)
    result = await runner.inspect("Question?", "id")
    assert result["claims"][0]["reason"] == "extraction_uncertain"
    assert result["claims"][0]["experimental_status"] == "INSUFFICIENT_EVIDENCE"


async def test_negation_is_passed_unchanged_to_local_nli(live, monkeypatch):
    runner, models, retriever, experiment = live
    models.answer = "No human has walked on Mars."
    retriever.snippets = ["A human has walked on Mars."]

    async def predict(pairs, timeout):
        assert pairs[0][1] == "No human has walked on Mars."
        return [signal("contradiction")]

    monkeypatch.setattr(experiment.model, "predict_async", predict)
    result = await runner.inspect("Has a human walked on Mars?", "id")
    assert result["claims"][0]["experimental_status"] == "CONTRADICTED"
    assert result["production_decision_authority"] is False


def test_route_is_disabled_in_production_and_from_nonlocal_clients():
    for settings, client_address, base_url in [
        (configured(aegis_local_nli_enabled=False), ("127.0.0.1", 50000), "http://localhost"),
        (configured(backend_env="production"), ("127.0.0.1", 50000), "http://localhost"),
        (configured(), ("203.0.113.8", 50000), "http://localhost"),
        (configured(), ("127.0.0.1", 50000), "http://example.com"),
    ]:
        with TestClient(create_app(settings), base_url=base_url, client=client_address) as client:
            response = client.post("/api/experimental/inspect-local-nli", json={"prompt": "Question?"})
            assert response.status_code == 404


def test_local_route_keeps_production_endpoint_separate(live, monkeypatch):
    runner, models, retriever, experiment = live
    settings = configured()
    pipeline = Pipeline(models, retriever, settings)
    app = create_app(settings, pipeline)
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as client:
        # The live endpoint's model is mocked; the production route is not altered by it.
        monkeypatch.setattr(
            app.state.local_nli_experiment.model, "predict_async", experiment.model.predict_async
        )
        response = client.post("/api/experimental/inspect-local-nli", json={"prompt": "Question?"})
        assert response.status_code == 200
        assert response.json()["production_decision_authority"] is False
        assert models.calls["verify"] == 0
        assert client.get("/api/health").json()["experimental_local_nli_enabled"] is True
