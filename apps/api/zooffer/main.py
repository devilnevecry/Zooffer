import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Any, Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import (
    auth,
    base,
    billing,
    community,
    content,
    directory,
    local,
    maps,
    matching,
    media,
    payhelp,
    pets,
    privacy,
    requests_api,
    stars,
    trust,
    welfare,
)
from .config import DIST, ROOT, settings
from .db import Database, checksums, first, installed, make_pool
from .http import configure
from .security import session_digest


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    pool = make_pool()
    pool.open()
    app.state.pool = pool
    try:
        yield
    finally:
        pool.close()


app = FastAPI(
    title="Zooffer",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
configure(app)
app.include_router(base.router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
for api in (
    billing,
    payhelp,
    stars,
    community,
    content,
    directory,
    requests_api,
    local,
    maps,
    matching,
    media,
    pets,
    privacy,
    trust,
    welfare,
):
    app.include_router(api.router, prefix="/api/v1")
templates = Jinja2Templates(directory=ROOT / "apps/api/templates")


@app.get("/health")
def health() -> base.Ok:
    return base.Ok()


@app.get("/ready")
def ready(db: Database) -> base.Ok:
    if installed(db) != checksums() or not (DIST / ".vite/manifest.json").is_file():
        raise HTTPException(503, "not_ready")
    return base.Ok()


@lru_cache
def manifest() -> dict[str, Any]:
    data: dict[str, dict[str, Any]] = json.loads((DIST / ".vite/manifest.json").read_text())
    return data["src/main.tsx"]


@app.get("/robots.txt", include_in_schema=False)
def robots() -> PlainTextResponse:
    rules = (
        "Disallow: /"
        if settings().mode != "production"
        else "Disallow: /app/\nDisallow: /api/\nDisallow: /staff\nDisallow: /lost/"
    )
    return PlainTextResponse(f"User-agent: *\n{rules}\nSitemap: {settings().origin}/sitemap.xml\n")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap() -> Response:
    entries = "".join(
        f"<url><loc>{settings().origin}{url}{lang}</loc></url>"
        for url in ("/", "/about", "/safety")
        for lang in ("", "?lang=en")
    )
    return Response(
        f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>',
        media_type="application/xml",
    )


@app.get("/", include_in_schema=False)
@app.get("/about", include_in_schema=False)
@app.get("/safety", include_in_schema=False)
@app.get("/cities/{city}", include_in_schema=False)
def public(
    request: Request, db: Database, city: str | None = None, lang: Literal["ru", "en"] = "ru"
) -> HTMLResponse:
    if city and not first(
        db, "SELECT id FROM city WHERE id=%s AND (enabled OR %s)", (city, not settings().external)
    ):
        raise HTTPException(404, "not_found")
    if not city:
        item = first(
            db,
            "SELECT id FROM city WHERE enabled OR %s ORDER BY id LIMIT 1",
            (not settings().external,),
        )
        city = item["id"] if item else None
    return templates.TemplateResponse(
        request,
        "public.html",
        {
            "path": request.url.path,
            "en": lang == "en",
            "lang": lang,
            "origin": settings().origin,
            "city": city,
            "preview": settings().mode != "production" or request.url.path.startswith("/cities/"),
        },
    )


@app.get("/staff", include_in_schema=False)
@app.get("/app/{route:path}", include_in_schema=False)
def shell(
    request: Request, db: Database, route: str = "", lang: Literal["ru", "en"] = "ru"
) -> Response:
    if route != "onboarding":
        user = first(
            db,
            """SELECT a.role FROM account a JOIN web_session s ON a.id=s.account_id
             WHERE s.digest=%s AND now()<s.expires AND NOT a.suspended""",
            (session_digest(request),),
        )
        if not user:
            return RedirectResponse(
                "/app/onboarding?lang=" + lang + "&next=" + request.url.path, 303
            )
        if request.url.path == "/staff" and user["role"] == "owner":
            raise HTTPException(404, "not_found")
    return templates.TemplateResponse(request, "app.html", {"bundle": manifest(), "lang": lang})


@app.get("/lost/{item}", include_in_schema=False)
def public_lost(
    item: UUID, request: Request, db: Database, lang: Literal["ru", "en"] = "ru"
) -> HTMLResponse:
    notice = local.public_report(db, item)
    return templates.TemplateResponse(
        request,
        "report.html",
        {"notice": notice, "lang": lang, "en": lang == "en"},
        status_code=200 if notice else 410,
    )


@app.get("/lost/{item}/photo", include_in_schema=False)
def public_photo(item: UUID, db: Database) -> Response:
    if not local.public_report(db, item):
        raise HTTPException(404, "not_found")
    row = first(
        db,
        "SELECT m.sealed FROM publication p JOIN media m ON m.id=p.media_id WHERE p.id=%s AND m.purpose='photo'",
        (item,),
    )
    if not row:
        raise HTTPException(404, "not_found")
    return media.image_response(row["sealed"])


app.mount("/", StaticFiles(directory=DIST, check_dir=False), name="static")
