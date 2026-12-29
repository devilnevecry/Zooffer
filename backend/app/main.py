import os
from importlib import import_module
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from .db import engine
from .auth import router as auth_router
from .core import router as core_router

app = FastAPI(
    title="Zooffer",
    version="2.0.0",
    docs_url=None if os.getenv("APP_ENV") != "test" else "/docs",
    redoc_url=None,
)
app.include_router(auth_router)
app.include_router(core_router)
for module_name in ("app.social", "app.billing"):
    try:
        module = import_module(module_name)
    except ModuleNotFoundError as exc:
        if (
            exc.name != module_name
            or os.getenv("APP_ENV", "production") == "production"
        ):
            raise
        continue
    app.include_router(module.router)
    if hasattr(module, "bot_router"):
        app.include_router(module.bot_router)


@app.middleware("http")
async def boundary(request: Request, call_next):
    # Proxy also must enforce a body limit for chunked requests.
    declared = request.headers.get("content-length")
    if declared and (not declared.isdecimal() or int(declared) > 9 * 1024 * 1024):
        return JSONResponse({"detail": "Request too large"}, 413)
    # Bearer-only auth. Reject cross-site browser mutations; webhook is signed separately.
    origin = request.headers.get("origin")
    if (
        origin
        and request.method not in ("GET", "HEAD", "OPTIONS")
        and origin.rstrip("/")
        != os.getenv("APP_ORIGIN", "http://localhost:3000").rstrip("/")
    ):
        return JSONResponse({"detail": "Origin mismatch"}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/healthz")
def health():
    return {"status": "ok"}


@app.get("/api/readyz")
def ready():
    try:
        with engine.connect() as c:
            if (
                c.execute(
                    text("SELECT 1 FROM schema_version WHERE version=1")
                ).scalar_one_or_none()
                != 1
            ):
                return JSONResponse({"status": "unavailable"}, 503)
        return {"status": "ok"}
    except SQLAlchemyError:
        return JSONResponse({"status": "unavailable"}, 503)
