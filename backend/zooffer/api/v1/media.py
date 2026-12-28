from __future__ import annotations

import re

from fastapi import APIRouter
from fastapi.responses import Response
from sqlalchemy import select

from zooffer.api.deps import DbSession, OptionalAuth
from zooffer.core.errors import NotFoundError
from zooffer.core.utils import utcnow
from zooffer.db.models import Animal, AnimalPhoto, Listing, User
from zooffer.services.listing_service import listing_visibility_filters
from zooffer.services.media import get_storage

router = APIRouter(tags=["media"])
MEDIA_KEY = re.compile(r"animals/[0-9a-f]{2}/[0-9a-f]{32}/(?:full|thumb)\.webp")


@router.get("/media/{key:path}")
async def serve_media(key: str, db: DbSession, auth: OptionalAuth) -> Response:
    # Only DB-backed animal files can be served; orphaned, private and archived photos
    # are not public even when someone knows the direct URL.
    missing = NotFoundError("Файл не найден", code="media_not_found")
    if MEDIA_KEY.fullmatch(key) is None:
        raise missing
    full_key = key.rsplit("/", 1)[0] + "/full.webp"
    row = (
        await db.execute(
            select(AnimalPhoto, Animal, User)
            .join(Animal, Animal.id == AnimalPhoto.animal_id)
            .join(User, User.id == Animal.owner_id)
            .where(AnimalPhoto.storage_key == full_key)
        )
    ).first()
    if row is None:
        raise missing
    _, animal, owner = row
    if animal.archived_at is not None or owner.status != "active":
        raise missing
    public = await db.scalar(
        select(Listing.id)
        .where(
            Listing.animal_id == animal.id,
            *listing_visibility_filters(utcnow()),
        )
        .limit(1)
    )
    privileged = auth is not None and (
        auth.user.id == animal.owner_id
        or (
            auth.user.role in {"moderator", "admin", "superadmin"}
            and auth.user.mfa_enabled
            and auth.session.mfa_verified_at is not None
        )
    )
    if public is None and not privileged:
        raise missing
    data = await get_storage().read(key)
    return Response(
        content=data,
        media_type="image/webp",
        headers={
            # Previously one-year immutable caching defeated moderation/deletion.
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
            "Cross-Origin-Resource-Policy": "same-site",
        },
    )
