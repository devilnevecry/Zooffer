import os
import re
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import IntegrityError
from starlette.middleware.base import RequestResponseEndpoint

from . import auth, billing, community, pairs, pets, staff
from .db import DB, migrate, pool
from .pages import page

origin = os.environ["ORIGIN"]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    pool.open(wait=True)
    try:
        migrate()
        yield
    finally:
        pool.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
limits: dict[tuple[str, str], deque[float]] = defaultdict(deque)


@app.middleware("http")
async def security(request: Request, call_next: RequestResponseEndpoint) -> Response:
    began = time.monotonic()
    path = request.url.path
    write = request.method not in ("GET", "HEAD")
    if write:
        if path != "/api/v1/webhook/telegram" and (
            request.headers.get("origin") != origin
            or request.headers.get("x-zooffer") != "1"
        ):
            return JSONResponse({"detail": "origin"}, 403)
        length = request.headers.get(
            "content-length", "0" if request.method == "DELETE" else ""
        )
        if not length.isdecimal() or int(length) > (
            4_000_000 if path.endswith("/media") else 32000
        ):
            return JSONResponse({"detail": "size"}, 413)
        auth = "/auth/" in path
        bucket = limits[
            (
                request.client.host if request.client else "",
                "login" if auth else "write",
            )
        ]
        start = time.monotonic()
        while bucket and bucket[0] < start - 60:
            bucket.popleft()
        if len(bucket) >= (20 if auth else 120):
            return JSONResponse({"detail": "limit"}, 429, headers={"Retry-After": "60"})
        bucket.append(start)
    res = await call_next(request)
    tile = re.fullmatch(
        r"(https://[a-zA-Z0-9.-]+)/[a-zA-Z0-9/{}/._-]+", os.getenv("TILES", "")
    )
    image_source = tile.group(1) if tile and path.startswith("/app/map") else ""
    res.headers.update(
        {
            "X-Request-ID": str(uuid4()),
            "Server-Timing": f"app;dur={(time.monotonic() - began) * 1000:.2f}",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": f"default-src 'self'; object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: {image_source}; frame-ancestors 'self' https://web.telegram.org",
            "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
        }
    )
    if path.startswith(("/api", "/app", "/staff")):
        res.headers.update(
            {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}
        )
    return res


@app.exception_handler(RequestValidationError)
async def invalid(req: Request, exc: RequestValidationError) -> Response:
    return JSONResponse(
        {"detail": "invalid", "fields": [e["loc"] for e in exc.errors()]}, 422
    )


@app.exception_handler(IntegrityError)
async def conflict(req: Request, exc: IntegrityError) -> Response:
    return JSONResponse({"detail": "conflict"}, 409)


@app.get("/health")
def health() -> dict[str, bool]:
    return {"alive": True}


@app.get("/ready")
def readiness(c: DB) -> dict[str, bool]:
    c.execute("select id from accounts limit 0")
    return {"ready": True}


for module in (auth, pets, pairs, community, staff, billing):
    app.include_router(module.router, prefix="/api/v1")

app.add_api_route("/{path:path}", page, methods=["GET"], include_in_schema=False)
