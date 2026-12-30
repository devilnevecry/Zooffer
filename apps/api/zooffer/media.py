import hashlib
import io
import warnings
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel

from .auth import Current, audit, require_staff
from .base import Ok
from .config import settings
from .content import missing
from .db import Database, first, one, rows
from .security import consume, vault

router = APIRouter()
type Purpose = Literal["photo", "proof", "vault"]
FORMATS = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}


class Asset(BaseModel):
    id: UUID
    purpose: Purpose
    created_at: datetime


def sanitize(raw: bytes, mime: str | None) -> bytes:
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "payload_too_large")
    if mime not in FORMATS:
        raise HTTPException(422, "image_format")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=list(FORMATS.values())) as source:
                if (
                    source.format != FORMATS[mime]
                    or source.width * source.height > 8_000_000
                    or max(source.size) > 8192
                    or getattr(source, "n_frames", 1) != 1
                ):
                    raise ValueError
                source.load()
                oriented = ImageOps.exif_transpose(source)
                oriented.thumbnail((2000, 2000))
                # Paste into a brand-new buffer, so EXIF, GPS, ICC and trailing payloads cannot propagate.
                clean = Image.new("RGB", oriented.size, "white")
                rgba = oriented.convert("RGBA")
                clean.paste(rgba, mask=rgba.getchannel("A"))
                out = io.BytesIO()
                clean.save(out, "JPEG", quality=88)
                return out.getvalue()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise HTTPException(422, "image_format") from None


@router.post("/media", status_code=201)
def upload(purpose: Purpose, file: UploadFile, user: Current, db: Database) -> Asset:
    consume(db, f"media:{user.id}", 30, 3600)
    data = sanitize(file.file.read(5 * 1024 * 1024 + 1), file.content_type)
    sha = hashlib.sha256(data).hexdigest()
    db.execute("SELECT 1 FROM account WHERE id=%s FOR UPDATE", (user.id,))
    if one(db, "SELECT count(*) AS total FROM media WHERE owner_id=%s", (user.id,))["total"] >= 100:
        raise HTTPException(409, "media_limit")
    result = one(
        db,
        """INSERT INTO media(owner_id,purpose,sealed,checksum) VALUES (%s,%s,%s,%s)
      RETURNING id,purpose,created_at""",
        (user.id, purpose, vault().encrypt(data), sha),
    )
    return Asset(**result)


def image_response(sealed: bytes) -> Response:
    return Response(
        vault().decrypt(sealed),
        media_type="image/jpeg",
        headers={
            "Content-Disposition": "inline; filename=zooffer.jpg",
            "Cross-Origin-Resource-Policy": "same-origin",
        },
    )


@router.get("/media")
def assets(user: Current, db: Database, purpose: Purpose, offset: int = 0) -> list[Asset]:
    if not 0 <= offset <= 100:
        raise HTTPException(422, "invalid_input")
    return [
        Asset(**row)
        for row in rows(
            db,
            "SELECT id,purpose,created_at FROM media WHERE owner_id=%s AND purpose=%s ORDER BY created_at DESC,id LIMIT 50 OFFSET %s",
            (user.id, purpose, offset),
        )
    ]


@router.get("/media/{item}", response_class=Response)
def download(item: UUID, user: Current, db: Database) -> Response:
    asset = first(db, "SELECT sealed FROM media WHERE id=%s AND owner_id=%s", (item, user.id))
    if not asset:
        missing()
    return image_response(asset["sealed"])


@router.delete("/media/{item}")
def remove(item: UUID, user: Current, db: Database) -> Ok:
    if not first(db, "DELETE FROM media WHERE id=%s AND owner_id=%s RETURNING id", (item, user.id)):
        missing()
    return Ok()


@router.get("/staff/queue/{item}/image", response_class=Response)
def review_photo(item: UUID, user: Current, db: Database) -> Response:
    require_staff(user, "moderator")
    result = first(
        db,
        """SELECT m.sealed FROM publication p JOIN media m ON p.media_id=m.id
         WHERE p.id=%s AND p.owner_id<>%s AND p.state='pending' AND m.purpose='photo'
         AND (p.kind<>'product' OR %s)
         AND (p.kind NOT IN ('service','product','shelter') OR EXISTS (
           SELECT 1 FROM listing l WHERE l.id=p.id AND l.verified_until>now() AND l.revoked_at IS NULL AND l.verified_by<>%s))""",
        (item, user.id, settings().catalog, user.id),
    )
    if not result:
        missing()
    audit(db, user, "review.image", item, "pending")
    return image_response(result["sealed"])
