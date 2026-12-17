import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import Settings
from app.evidence import WikipediaRetriever
from app.local_nli import MANIFEST
from app.local_nli_experiment import ExperimentalNLIRequest, LocalNLIExperiment
from app.local_nli_live import ExperimentalInspectionRequest, LocalNLILiveInspection
from app.pipeline import Pipeline, elapsed
from app.providers import ProviderError, RemoteModels, Transport, upstream_timeout
from app.schemas import HealthResponse, InspectRequest, InspectResponse, ProviderObservation
from app.structured_verification import (
    StructuredInspection,
    StructuredInspectionRequest,
    StructuredVerifier,
    WikidataProvider,
)

logger = logging.getLogger("aegis")


def create_app(settings: Settings | None = None, pipeline: Pipeline | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(
            level=getattr(logging, settings.log_level.upper(), logging.INFO), format="%(message)s"
        )
        # httpx INFO includes URLs; don't log prompts in Wikipedia search query strings.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        async with httpx.AsyncClient(
            timeout=upstream_timeout(settings.request_timeout_seconds),
            follow_redirects=False,
            http2=False,
            limits=httpx.Limits(
                max_connections=settings.max_concurrency,
                max_keepalive_connections=min(4, settings.max_concurrency),
                keepalive_expiry=5.0,
            ),
        ) as client:
            transport = Transport(client, settings)
            risk_model = None
            if settings.risk_model_path:
                from app.research import RiskModel

                risk_model = RiskModel.load(settings.risk_model_path)
            app.state.pipeline = pipeline or Pipeline(
                RemoteModels(transport, settings),
                WikipediaRetriever(transport, subject_aware=settings.aegis_primary_verifier == "local_onnx"),
                settings,
                risk_model,
            )
            app.state.active = 0
            app.state.provider_observations = {}
            primary_local = getattr(app.state.pipeline, "local_nli", None)
            development_nli = settings.aegis_local_nli_enabled and settings.backend_env == "development"
            local_runtime = primary_local or (LocalNLIExperiment(settings) if development_nli else None)
            app.state.local_nli_experiment = local_runtime if development_nli else None
            app.state.local_nli_live = (
                LocalNLILiveInspection(app.state.local_nli_experiment, app.state.pipeline)
                if app.state.local_nli_experiment is not None
                else None
            )
            app.state.structured = (
                StructuredInspection(
                    StructuredVerifier(WikidataProvider(transport)),
                    app.state.pipeline,
                    LocalNLILiveInspection(local_runtime, app.state.pipeline) if local_runtime else None,
                )
                if settings.aegis_structured_verification_enabled
                else None
            )
            try:
                yield
            finally:
                if local_runtime is not None:
                    local_runtime.model.close()

    app = FastAPI(title="Project Aegis", version="0.1.0", lifespan=lifespan)

    def local_request(request: Request) -> bool:
        return (
            request.client is not None
            and request.client.host in {"127.0.0.1", "::1"}
            and request.url.hostname in {"localhost", "127.0.0.1", "::1"}
        )

    @app.post("/api/experimental/local-nli")
    async def experimental_local_nli(payload: ExperimentalNLIRequest, request: Request):
        experiment = app.state.local_nli_experiment
        if experiment is None or not local_request(request):
            raise HTTPException(status_code=404, detail="Local NLI experiment is disabled")
        return await experiment.evaluate(payload)

    @app.post("/api/experimental/inspect-local-nli")
    async def experimental_inspect_local_nli(payload: ExperimentalInspectionRequest, request: Request):
        # Development diagnostics must never become a remotely reachable production verdict path.
        if app.state.local_nli_live is None or not local_request(request):
            raise HTTPException(status_code=404, detail="Local NLI live inspection is unavailable")
        if app.state.active >= settings.max_active_inspections:
            return JSONResponse(
                {"error": "service_busy", "request_id": request.state.request_id}, status_code=429
            )
        app.state.active += 1
        try:
            return await asyncio.wait_for(
                app.state.local_nli_live.inspect(
                    payload.prompt, request.state.request_id, payload.retrieval_strategy
                ),
                timeout=settings.inspection_timeout_seconds,
            )
        except asyncio.TimeoutError:
            return JSONResponse(
                {"error": "inspection_timeout", "request_id": request.state.request_id}, status_code=504
            )
        finally:
            app.state.active -= 1

    @app.post("/api/experimental/inspect-structured")
    @app.post("/api/guardrail/inspect-structured")
    async def inspect_structured(payload: StructuredInspectionRequest, request: Request):
        legacy = request.url.path.startswith("/api/experimental/")
        if app.state.structured is None or (
            legacy and (settings.backend_env != "development" or not local_request(request))
        ):
            raise HTTPException(status_code=404, detail="Structured verification is unavailable")
        if app.state.active >= settings.max_active_inspections:
            return JSONResponse(
                {"error": "service_busy", "request_id": request.state.request_id}, status_code=429
            )
        app.state.active += 1
        try:
            result = await asyncio.wait_for(
                app.state.structured.inspect(payload, request.state.request_id),
                timeout=settings.inspection_timeout_seconds,
            )
            if not legacy:
                result["scope"] = "structured_companion"
            if any(row["structured"]["status"] == "STRUCTURED_ERROR" for row in result["claims"]):
                observe_provider("wikidata", "structured_provider_error")
            elif result["provider_accounting"].get("requests") or result["provider_accounting"].get(
                "cache_hits"
            ):
                observe_provider("wikidata", "healthy")
            return result
        except asyncio.TimeoutError:
            return JSONResponse(
                {"error": "inspection_timeout", "request_id": request.state.request_id}, status_code=504
            )
        finally:
            app.state.active -= 1

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[s.strip() for s in settings.allowed_origins.split(",") if s.strip()],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_metadata(request: Request, call_next):
        request.state.request_id = str(uuid4())
        start = perf_counter()
        # Bound the actual body, including chunked bodies, before JSON parsing.
        if request.method == "POST":
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 80_000:
                    return JSONResponse(
                        {"error": "request_too_large", "request_id": request.state.request_id},
                        status_code=413,
                        headers={"X-Request-ID": request.state.request_id},
                    )
            request._body = bytes(body)
        try:
            response = await call_next(request)
        except Exception:
            logger.error(json.dumps({"event": "internal_error", "request_id": request.state.request_id}))
            response = JSONResponse(
                {"error": "internal_error", "request_id": request.state.request_id}, status_code=500
            )
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request.state.request_id,
                    "status": response.status_code,
                    "latency_ms": elapsed(start),
                }
            )
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        return JSONResponse(
            {
                "error": "invalid_request",
                "request_id": request.state.request_id,
                "details": [
                    {"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()
                ],
            },
            status_code=422,
        )

    @app.exception_handler(ProviderError)
    async def provider_error(request: Request, exc: ProviderError):
        observe_provider(exc.provider, exc.code)
        logger.warning(
            json.dumps(
                {
                    "event": "provider_failure",
                    "request_id": request.state.request_id,
                    "provider": exc.provider,
                    "code": exc.code,
                }
            )
        )
        return JSONResponse(
            {"error": exc.code, "provider": exc.provider, "request_id": request.state.request_id},
            status_code=exc.status,
        )

    def observe_provider(provider: str, code: str):
        if code == "not_used":
            return
        # Last observation is process-local and timestamped, not a live health guarantee.
        status = "healthy" if code == "healthy" else "degraded"
        if code in {
            "not_configured",
            "http_401",
            "http_403",
            "authentication_failed",
            "access_denied",
            "invalid_configuration",
        }:
            status = "unavailable"
        app.state.provider_observations[provider] = ProviderObservation(
            status=status, code=code, observed_at=datetime.now(timezone.utc).isoformat()
        )

    @app.get("/api/health", response_model=HealthResponse)
    async def health():
        groq_configured = bool(settings.groq_api_key.get_secret_value())
        hf_configured = bool(settings.hf_token.get_secret_value())
        cf_configured = bool(
            settings.cloudflare_account_id and settings.cloudflare_api_token.get_secret_value()
        )
        embedding_configured = (
            cf_configured if settings.aegis_embedding_provider == "cloudflare" else hf_configured
        )
        local = settings.aegis_primary_verifier == "local_onnx"
        verifier_provider = "local_onnx" if local else "huggingface"
        verifier_key = "local_onnx_nli" if local else "huggingface_nli"
        runtime = getattr(app.state.pipeline, "local_nli", None)
        verifier_configured = (
            bool(runtime and all((runtime.model.path / filename).is_file() for filename in MANIFEST["files"]))
            if local
            else hf_configured
        )
        embedding_key = f"{settings.aegis_embedding_provider}_embeddings"
        return {
            "status": "configured"
            if groq_configured and verifier_configured and (local or embedding_configured)
            else "degraded",
            "version": "0.1.0",
            "provider_status_kind": "configuration_only_not_live_probe",
            "verification_mode": "three_way_nli" if local or settings.hf_nli_url else "binary_entailment",
            "verifier_provider": verifier_provider,
            "verifier_model": MANIFEST["model_id"] if local else settings.hf_nli_model,
            "embedding_provider": settings.aegis_embedding_provider,
            "embedding_model": (
                settings.cloudflare_embedding_model
                if settings.aegis_embedding_provider == "cloudflare"
                else settings.hf_embedding_model
            ),
            "embedding_pooling": (
                settings.cloudflare_embedding_pooling
                if settings.aegis_embedding_provider == "cloudflare"
                else None
            ),
            "embedding_dimension": (
                384 if settings.aegis_embedding_provider == "cloudflare" else settings.hf_embedding_dimension
            ),
            "verdict_authority": "rules",
            "shadow_mode": settings.aegis_learned_verifier_mode,
            "shadow_model_status": app.state.pipeline.shadow_verifier.status,
            "shadow_error_code": app.state.pipeline.shadow_verifier.error_code,
            "experimental_local_nli_enabled": app.state.local_nli_live is not None,
            "experimental_structured_enabled": app.state.structured is not None
            and settings.backend_env == "development",
            "structured_verification_enabled": app.state.structured is not None,
            "embedding_fallback": "lexical" if local else "none",
            "providers": {
                "groq": "configured" if groq_configured else "not_configured",
                embedding_key: "configured" if embedding_configured else "not_configured",
                verifier_key: "configured" if verifier_configured else "not_configured",
                "wikipedia": "configured",
                **({"wikidata": "configured"} if app.state.structured else {}),
            },
            "provider_observations": app.state.provider_observations,
            "limits": {
                "max_claims": settings.max_claims,
                "max_evidence_per_claim": settings.max_evidence_per_claim,
            },
        }

    @app.post("/api/guardrail/inspect", response_model=InspectResponse)
    async def inspect(payload: InspectRequest, request: Request):
        if app.state.active >= settings.max_active_inspections:
            return JSONResponse(
                {"error": "service_busy", "request_id": request.state.request_id},
                status_code=429,
                headers={"Retry-After": "5"},
            )
        app.state.active += 1
        try:
            result = await asyncio.wait_for(
                app.state.pipeline.inspect(payload, request.state.request_id),
                timeout=settings.inspection_timeout_seconds,
            )
        except asyncio.TimeoutError:
            return JSONResponse(
                {"error": "inspection_timeout", "request_id": request.state.request_id}, status_code=504
            )
        finally:
            app.state.active -= 1
        for provider, code in result.telemetry.providers.items():
            observe_provider(provider, code)
        logger.info(
            json.dumps(
                {
                    "event": "inspection",
                    "request_id": result.request_id,
                    "verdict": result.verdict,
                    "claim_count": len(result.claims),
                    "evidence_count": sum(len(c.evidence) for c in result.claims),
                    **result.telemetry.model_dump(),
                }
            )
        )
        return result

    return app


app = create_app()
