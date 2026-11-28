"""FastAPI application: /api/v1 routes, CORS, error mapping, OpenTelemetry instrumentation."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import eval as eval_api
from app.api import labels, policies, postings, runs, stats
from app.core.config import get_settings
from app.core.db import get_engine
from app.core.logging import setup_logging
from app.core.telemetry import instrument_celery, instrument_common, setup_telemetry
from app.services.policy_service import PolicyError

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)
    setup_telemetry("labeler-api")

    app = FastAPI(
        title="Policy Labeling API",
        version="0.1.0",
        description="Labels job postings against a versioned, editable policy with an LLM agent.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for router in (
        postings.router,
        labels.router,
        policies.router,
        runs.router,
        eval_api.router,
        stats.router,
    ):
        app.include_router(router, prefix=API_PREFIX)

    @app.exception_handler(PolicyError)
    def _policy_error(_request: Request, exc: PolicyError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc), "errors": exc.errors})

    @app.exception_handler(LookupError)
    def _not_found(_request: Request, exc: LookupError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    @app.exception_handler(ValueError)
    def _bad_request(_request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content={"detail": str(exc)})

    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app, excluded_urls="health")
    instrument_common(engine=get_engine())
    instrument_celery()  # injects traceparent into enqueued tasks
    return app


app = create_app()
