import hmac
import logging
import secrets
import time
from collections import Counter
from typing import Any
from urllib.parse import urlsplit

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from psycopg_pool import PoolTimeout
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import settings
from .security import digest, session_digest, throttle

stats: Counter[str] = Counter()
logger = logging.getLogger("uvicorn.error")
WEBHOOK = "/api/v1/webhook/telegram"


def problem(code: str, status: int, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"detail": code}, status_code=status, headers=headers)


async def dispatch(request: Request, call_next: RequestResponseEndpoint) -> Response:
    cfg = settings()
    path = request.url.path
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if path == WEBHOOK:
            supplied = request.headers.get("x-telegram-bot-api-secret-token", "")
            if (
                request.method != "POST"
                or cfg.billing == "off"
                or not cfg.webhook_secret
                or not hmac.compare_digest(
                    supplied.encode(), cfg.webhook_secret.get_secret_value().encode()
                )
            ):
                return problem("webhook", 403)
            request.state.telegram_verified = True
        else:
            if (
                request.headers.get("origin") != cfg.origin
                or request.headers.get("x-zooffer") != "1"
            ):
                return problem("origin", 403)
            if cfg.cookie in request.cookies:
                csrf = digest("csrf", session_digest(request))
                if not hmac.compare_digest(
                    request.headers.get("x-csrf-token", "").encode(), csrf.encode()
                ):
                    return problem("csrf", 403)
        ip = request.client.host if request.client else "local"
        # Reserve a separate bucket for identity operations. Never trust arbitrary X-Forwarded-For.
        limit = 40 if path.startswith("/api/v1/auth/") else 240
        if path != WEBHOOK:
            await run_in_threadpool(throttle, request.app.state.pool, f"{ip}:{limit}", limit)
        ceiling = 5 * 1024 * 1024 + 4096 if path == "/api/v1/media" else 65536
        length = request.headers.get(
            "content-length", "" if "transfer-encoding" in request.headers else "0"
        )
        if not length.isdigit() or len(length) > 9:
            return problem("length_required", 411)
        if int(length) > ceiling:
            return problem("payload_too_large", 413)
    return await call_next(request)


async def boundary(request: Request, call_next: RequestResponseEndpoint) -> Response:
    start = time.monotonic()
    request.state.started_at = start
    request_id = secrets.token_hex(12)
    try:
        response = await dispatch(request, call_next)
    except HTTPException as exc:
        response = problem(str(exc.detail), exc.status_code, dict(exc.headers or {}))
    except (
        psycopg.IntegrityError,
        psycopg.errors.SerializationFailure,
        psycopg.errors.DeadlockDetected,
    ):
        response = problem("conflict", 409)
    except (PoolTimeout, psycopg.OperationalError, psycopg.errors.UndefinedTable):
        response = problem("unavailable", 503)
    except Exception as exc:
        # Never log raw SQL parameters, Telegram updates or validation inputs.
        logger.error('{"id":"%s","error":"%s"}', request_id, type(exc).__name__)
        response = problem("internal", 500)
    path = request.url.path
    delay = round((time.monotonic() - start) * 1000)
    stats["requests"] += 1
    stats["milliseconds"] += delay
    stats[f"http_{response.status_code // 100}xx"] += 1
    if delay > 500:
        stats["slow"] += 1
    if not path.startswith("/assets/"):
        logger.info(
            '{"id":"%s","method":"%s","status":%d,"ms":%d}',
            request_id,
            request.method,
            response.status_code,
            delay,
        )
    headers = response.headers
    headers["X-Request-ID"] = request_id
    headers["X-Content-Type-Options"] = "nosniff"
    headers["Referrer-Policy"] = "no-referrer"
    headers["Permissions-Policy"] = "geolocation=(self),camera=(),microphone=(),payment=()"
    headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self'; "
        "img-src 'self' blob: data:; font-src 'self'; connect-src 'self'; "
        "form-action 'self'; base-uri 'none'; frame-ancestors 'self' https://web.telegram.org https://*.web.telegram.org"
    )
    if settings().external:
        headers["Strict-Transport-Security"] = "max-age=31536000"
    if path.startswith(("/app", "/staff", "/api/", "/lost/")) or response.status_code >= 400:
        headers["X-Robots-Tag"] = "noindex, nofollow"
    if not path.startswith("/assets/"):
        headers["Cache-Control"] = "private, no-store"
    return response


def configure(app: FastAPI) -> None:
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=[urlsplit(settings().origin).hostname or "invalid"]
    )
    app.middleware("http")(boundary)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return problem("invalid_input", 422)

    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request) -> dict[str, Any]:
        token = settings().metrics_token
        if not token or not hmac.compare_digest(
            request.headers.get("authorization", "").encode(),
            b"Bearer " + token.get_secret_value().encode(),
        ):
            raise HTTPException(404, "not_found")
        return {"process": dict(stats), "pool": request.app.state.pool.get_stats()}
