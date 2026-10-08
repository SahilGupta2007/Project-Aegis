import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import Settings
from app.evidence import WikipediaRetriever
from app.pipeline import Pipeline, elapsed
from app.providers import ProviderError, RemoteModels, Transport
from app.schemas import HealthResponse, InspectRequest, InspectResponse, ProviderObservation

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
            timeout=settings.request_timeout_seconds,
            follow_redirects=False,
            limits=httpx.Limits(max_connections=settings.max_concurrency),
        ) as client:
            transport = Transport(client, settings)
            risk_model = None
            if settings.risk_model_path:
                from app.research import RiskModel

                risk_model = RiskModel.load(settings.risk_model_path)
            app.state.pipeline = pipeline or Pipeline(
                RemoteModels(transport, settings), WikipediaRetriever(transport), settings, risk_model
            )
            app.state.active = 0
            app.state.provider_observations = {}
            yield

    app = FastAPI(title="Project Aegis", version="0.1.0", lifespan=lifespan)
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
        if code in {"not_configured", "http_401", "http_403"}:
            status = "unavailable"
        app.state.provider_observations[provider] = ProviderObservation(
            status=status, code=code, observed_at=datetime.now(timezone.utc).isoformat()
        )

    @app.get("/api/health", response_model=HealthResponse)
    async def health():
        groq_configured = bool(settings.groq_api_key.get_secret_value())
        hf_configured = bool(settings.hf_token.get_secret_value())
        return {
            "status": "configured" if groq_configured and hf_configured else "degraded",
            "version": "0.1.0",
            "provider_status_kind": "configuration_only_not_live_probe",
            "verification_mode": "three_way_nli" if settings.hf_nli_url else "binary_entailment",
            "verifier_model": settings.hf_nli_model,
            "verdict_authority": "rules",
            "shadow_mode": settings.aegis_learned_verifier_mode,
            "shadow_model_status": app.state.pipeline.shadow_verifier.status,
            "shadow_error_code": app.state.pipeline.shadow_verifier.error_code,
            "providers": {
                "groq": "configured" if groq_configured else "not_configured",
                "huggingface_embeddings": "configured" if hf_configured else "not_configured",
                "huggingface_nli": "configured" if hf_configured else "not_configured",
                "wikipedia": "configured",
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
