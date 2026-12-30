"""Shared authorization and moderation for owner-authored publications."""

import re
import unicodedata
from datetime import datetime
from typing import Literal, NoReturn
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .auth import Current, Member, audit, require_staff
from .base import Input, Ok
from .config import settings
from .db import Conn, Database, Row, first, one, rows
from .security import digest

router = APIRouter()
type State = Literal["private", "pending", "published", "rejected", "closed"]
type Kind = Literal[
    "pet",
    "post",
    "story",
    "group",
    "comment",
    "walk",
    "lost",
    "service",
    "place",
    "product",
    "shelter",
    "review",
    "hazard",
]


def missing() -> NoReturn:
    raise HTTPException(404, "not_found")


def safe_text(value: str) -> str:
    """Human review remains required. Reject common contact and precision leaks before storage."""
    normalized = unicodedata.normalize("NFKC", value)
    if any(unicodedata.category(c) in ("Cf", "Cs", "Cc") and c != "\n" for c in normalized):
        raise HTTPException(422, "text_invalid")
    if re.search(
        r"@|(?:https?:|www\.|\bt\.me/)|(?:\d[\s.()+–-]*){7}|\d{1,3}[.,]\d{4,}|[<>]|\b[\w-]+\.(ru|com|me|рф|io|net|org)\b",
        normalized,
        re.I,
    ):
        raise HTTPException(422, "private_info")
    return normalized.strip()


def new_key(db: Conn, user: Member, action: str, key: UUID, body: Input) -> tuple[UUID, bool]:
    fingerprint = digest(action, body.model_dump_json())
    item = first(
        db,
        """INSERT INTO request_key(owner_id,key,action,fingerprint) VALUES(%s,%s,%s,%s)
        ON CONFLICT DO NOTHING RETURNING result""",
        (user.id, key, action, fingerprint),
    )
    if item:
        return item["result"], True
    item = one(db, "SELECT * FROM request_key WHERE owner_id=%s AND key=%s", (user.id, key))
    if item["action"] != action or item["fingerprint"] != fingerprint:
        raise HTTPException(409, "key_reused")
    return item["result"], False


def own(db: Conn, user: Member, item: UUID, kind: Kind, revision: int | None = None) -> Row:
    current = first(
        db,
        "SELECT * FROM publication WHERE id=%s AND kind=%s AND owner_id=%s FOR UPDATE",
        (item, kind, user.id),
    )
    if not current:
        missing()
    if revision is not None and current["revision"] != revision:
        raise HTTPException(409, "stale")
    return current


def check_media(db: Conn, user: Member, media_id: UUID | None, purpose: str = "photo") -> None:
    if media_id and not first(
        db,
        "SELECT 1 FROM media WHERE owner_id=%s AND id=%s AND purpose=%s",
        (user.id, media_id, purpose),
    ):
        missing()


def publish(
    db: Conn,
    user: Member,
    item: UUID,
    kind: Kind,
    *,
    title: str = "",
    body: str = "",
    media_id: UUID | None = None,
    visible: bool = True,
) -> None:
    check_media(db, user, media_id)
    db.execute(
        """INSERT INTO publication(id,owner_id,kind,state,title,body,media_id)
       VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (
            item,
            user.id,
            kind,
            "pending" if visible else "private",
            safe_text(title),
            safe_text(body),
            media_id,
        ),
    )


def revise(
    db: Conn,
    user: Member,
    item: UUID,
    kind: Kind,
    revision: int,
    *,
    title: str = "",
    body: str = "",
    media_id: UUID | None = None,
    visible: bool = True,
) -> None:
    own(db, user, item, kind, revision)
    check_media(db, user, media_id)
    db.execute(
        """UPDATE publication SET state=%s,title=%s,body=%s,media_id=%s,
        revision=revision+1,reviewed_at=NULL,reason=NULL,updated_at=now() WHERE id=%s""",
        ("pending" if visible else "private", safe_text(title), safe_text(body), media_id, item),
    )


class ReviewCard(BaseModel):
    id: UUID
    kind: Kind
    title: str
    body: str
    media_id: UUID | None
    revision: int
    updated_at: datetime

    organization: str | None = None
    details: str | None = None
    category: str | None = None


class Decision(Input):
    revision: int = Field(gt=0)
    approved: bool
    reason: str = Field(min_length=3, max_length=240)


@router.get("/staff/queue")
def queue(user: Current, db: Database) -> list[ReviewCard]:
    require_staff(user, "moderator")
    return [
        ReviewCard(**r)
        for r in rows(
            db,
            """SELECT p.*,l.organization,l.details,l.category FROM publication p LEFT JOIN listing l ON l.id=p.id
        JOIN account a ON a.id=p.owner_id WHERE p.state='pending' AND NOT a.suspended
        AND p.owner_id<>%s AND (p.kind<>'product' OR %s)
        AND (p.kind NOT IN ('product','shelter','service') OR (l.verified_until>now() AND l.revoked_at IS NULL AND l.verified_by<>%s))
        ORDER BY p.updated_at,p.id LIMIT 50""",
            (user.id, settings().catalog, user.id),
        )
    ]


@router.post("/staff/queue/{item}/decide")
def review(item: UUID, body: Decision, user: Current, db: Database) -> Ok:
    require_staff(user, "moderator")
    record = first(
        db, "SELECT * FROM publication WHERE id=%s AND owner_id<>%s FOR UPDATE", (item, user.id)
    )
    if not record:
        missing()
    if record["kind"] in ("service", "shelter", "product") and (
        (record["kind"] == "product" and not settings().catalog)
        or not first(
            db,
            "SELECT id FROM listing WHERE id=%s AND verified_until>now() AND revoked_at IS NULL AND verified_by<>%s FOR UPDATE",
            (item, user.id),
        )
    ):
        missing()
    state = "published" if body.approved else "rejected"
    if record["revision"] != body.revision:
        raise HTTPException(409, "stale")
    if record["state"] == state:
        return Ok()
    if record["state"] != "pending":
        raise HTTPException(409, "conflict")
    db.execute(
        "UPDATE publication SET state=%s,reason=%s,reviewed_at=now() WHERE id=%s",
        (state, safe_text(body.reason), item),
    )
    audit(db, user, "review." + state, item, body.reason)
    return Ok()
