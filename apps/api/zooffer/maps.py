"""Fixed-provider raster gateway. Only the configured city viewport can be requested."""

import io
import math
from functools import lru_cache

import httpx
from fastapi import APIRouter, HTTPException, Response
from PIL import Image, ImageDraw
from pydantic import BaseModel

from .auth import Current
from .config import settings
from .content import missing
from .db import Database, one
from .security import consume

router = APIRouter()
MAX_TILE = 512_000


class MapSource(BaseModel):
    enabled: bool
    attribution: str | None
    fixture: bool


@router.get("/map/source")
def source(user: Current) -> MapSource:
    cfg = settings()
    fixture = cfg.mode == "test" and not cfg.tile_url
    return MapSource(
        enabled=bool(cfg.tile_url) or fixture,
        attribution="QA · Test grid" if fixture else cfg.tile_attribution,
        fixture=fixture,
    )


def in_bounds(z: int, x: int, y: int, lat: float, lon: float) -> bool:
    if z < 10 or z > 14 or not (0 <= x < 2**z and 0 <= y < 2**z):
        return False
    cx = (lon + 180) / 360 * 2**z
    cy = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2**z
    margin = 4 + 2 ** (z - 10)
    return bool(abs(cx - x) <= margin and abs(cy - y) <= margin)


def fetch_tile(client: httpx.Client, template: str, z: int, x: int, y: int) -> bytes:
    try:
        with client.stream(
            "GET",
            template.format(z=z, x=x, y=y),
            follow_redirects=False,
            headers={"Accept": "image/png", "Accept-Encoding": "identity"},
        ) as result:
            if (
                result.status_code != 200
                or result.headers.get("content-type", "").split(";")[0] != "image/png"
                or result.headers.get("content-encoding", "identity") != "identity"
            ):
                raise ValueError
            content = bytearray()
            for chunk in result.iter_bytes(chunk_size=16384):
                if len(content) + len(chunk) > MAX_TILE:
                    raise ValueError
                content.extend(chunk)
            with Image.open(io.BytesIO(content), formats=["PNG"]) as tile:
                if tile.size not in ((256, 256), (512, 512)):
                    raise ValueError
                tile.verify()
            return bytes(content)
    except (httpx.HTTPError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(503, "tiles_unavailable") from None


@lru_cache
def fixture_tile() -> bytes:
    # Deterministic transport test, visibly synthetic and unreachable in dev, staging or production.
    tile = Image.new("RGB", (256, 256), "#e8f0fd")
    pen = ImageDraw.Draw(tile)
    pen.rectangle((0, 0, 255, 255), outline="#a1b5d3")
    pen.text((80, 115), "QA / TEST GRID", fill="#40597d")
    buf = io.BytesIO()
    tile.save(buf, format="PNG")
    return buf.getvalue()


@router.get("/map/tiles/{z}/{x}/{y}.png", response_class=Response)
def tile(z: int, x: int, y: int, user: Current, db: Database) -> Response:
    cfg = settings()
    center = one(db, "SELECT lat,lon FROM city WHERE id=%s", (user.city,))
    if not in_bounds(z, x, y, center["lat"], center["lon"]):
        missing()
    if cfg.tile_url:
        consume(db, "tiles:" + str(user.id), 200, 60)
        consume(db, "tile-provider", cfg.tile_quota, 86400)
        # Charge attempts before upstream I/O. Release the global quota lock even on timeout.
        db.commit()
        with httpx.Client(timeout=3.0) as client:
            content = fetch_tile(client, cfg.tile_url, z, x, y)
    elif cfg.mode == "test":
        content = fixture_tile()
    else:
        missing()
    return Response(content, media_type="image/png")
