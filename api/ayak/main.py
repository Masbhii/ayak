from __future__ import annotations

import logging
import os
import time
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .errors import AppError
from .routes import RateLimiter, router
from .store import DatasetStore

logger = logging.getLogger("ayak.api")


def _parse_origins() -> list[str]:
    raw = os.getenv("WEB_ORIGIN", "http://localhost:3000")
    return [o.strip() for o in raw.split(",") if o.strip()]


def _error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if details:
        err["details"] = details
    return {"error": err}


def create_app(
    store: DatasetStore | None = None,
    rate_limiter: RateLimiter | None = None,
    llm_rate_limiter: RateLimiter | None = None,
) -> FastAPI:
    application = FastAPI(title="Ayak API", version="1.1.0")
    application.state.store = store or DatasetStore()
    application.state.rate_limiter = rate_limiter or RateLimiter()
    application.state.llm_rate_limiter = llm_rate_limiter or RateLimiter(max_requests=10, window_seconds=3600)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=_parse_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def request_context_middleware(request: Request, call_next: Any) -> Any:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        start = time.monotonic()
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = round((time.monotonic() - start) * 1000, 1)
            logger.exception(
                "request_failed method=%s path=%s status=500 duration_ms=%s request_id=%s",
                request.method,
                request.url.path,
                duration_ms,
                request_id,
            )
            response = JSONResponse(
                status_code=500,
                content=_error_body(
                    "INTERNAL_ERROR",
                    "Terjadi kesalahan pada server.",
                    {"requestId": request_id},
                ),
            )
        duration_ms = round((time.monotonic() - start) * 1000, 1)
        route = request.scope.get("route")
        path_template = getattr(route, "path", request.url.path)
        logger.info(
            "request method=%s path=%s status=%s duration_ms=%s request_id=%s",
            request.method,
            path_template,
            response.status_code,
            duration_ms,
            request_id,
        )
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @application.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content=_error_body(exc.code, exc.message, exc.details),
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        issues = [
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "msg": str(err.get("msg", "")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_error_body(
                "INVALID_REQUEST",
                "Permintaan tidak valid.",
                {"issues": issues},
            ),
        )

    application.include_router(router)
    return application


app = create_app()
