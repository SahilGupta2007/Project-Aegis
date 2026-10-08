from fastapi.testclient import TestClient

from app.main import create_app
from app.pipeline import Pipeline
from tests.test_pipeline import FakeModels, FakeRetriever, settings


def test_health_distinguishes_configuration_from_timestamped_observations():
    config = settings()
    pipeline = Pipeline(FakeModels(), FakeRetriever(fail=True), config)
    with TestClient(create_app(config, pipeline)) as client:
        initial = client.get("/api/health").json()
        assert initial["provider_observations"] == {}
        assert initial["providers"]["wikipedia"] == "configured"
        result = client.post("/api/guardrail/inspect", json={"prompt": "Tower"})
        assert result.status_code == 200
        assert result.json()["verdict"] == "REVIEW"
        health = client.get("/api/health").json()
        assert health["provider_status_kind"] == "configuration_only_not_live_probe"
        assert health["provider_observations"]["groq"]["status"] == "healthy"
        assert health["provider_observations"]["wikipedia"]["status"] == "degraded"
        assert health["provider_observations"]["wikipedia"]["observed_at"]
        assert "huggingface_nli" not in health["provider_observations"]
        assert client.get("/openapi.json").status_code == 200
        assert client.get("/docs").status_code == 200


def test_health_records_safe_provider_failure_without_inference_probe():
    config = settings()
    models = FakeModels(fail="groq")
    with TestClient(create_app(config, Pipeline(models, FakeRetriever(), config))) as client:
        assert client.post("/api/guardrail/inspect", json={"prompt": "Tower"}).status_code == 429
        health = client.get("/api/health").json()
        assert health["provider_observations"]["groq"]["code"] == "rate_limited"
        assert health["provider_observations"]["groq"]["status"] == "degraded"
        assert models.embedded == []
