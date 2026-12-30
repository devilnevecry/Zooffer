"""A time-limited organization check is independent of publication moderation."""

from datetime import UTC, datetime, timedelta
from typing import Literal, Self
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import AwareDatetime, Field, StrictBool, model_validator

from .auth import Current, Member, audit, require_staff
from .base import Input, Ok
from .community import Concern, Created, Toggle, raise_concern
from .config import settings
from .content import State, missing, new_key, own, publish, safe_text
from .db import Conn, Database, Row, first, rows, sql
from .local import area
from .media import image_response
from .trust import notify

router = APIRouter()
type ListingKind = Literal["service", "shelter", "product"]
type ListingCategory = Literal[
    "grooming", "training", "sitting", "veterinary", "shelter", "care", "gear", "food"
]
CATEGORIES: dict[ListingKind, tuple[ListingCategory, ...]] = {
    "service": ("grooming", "training", "sitting", "veterinary"),
    "shelter": ("shelter",),
    "product": ("care", "gear", "food"),
}


def gate(kind: ListingKind) -> None:
    if kind == "product" and not settings().catalog:
        missing()


class Application(Input):
    key: UUID
    kind: ListingKind
    district: str = Field(max_length=40)
    title: str = Field(min_length=2, max_length=90)
    organization: str = Field(min_length=2, max_length=100)
    category: ListingCategory
    body: str = Field(min_length=10, max_length=1000)
    details: str = Field(min_length=3, max_length=500)
    media_id: UUID | None = None
    representative: StrictBool

    @model_validator(mode="after")
    def validate_listing(self) -> Self:
        if not self.representative or self.category not in CATEGORIES[self.kind]:
            raise ValueError("invalid application")
        return self


class Listing(Created):
    kind: ListingKind
    category: ListingCategory
    district: str
    organization: str
    title: str
    body: str
    details: str
    available: bool
    state: State
    mine: bool
    photo: bool
    verified: bool
    verified_until: datetime | None
    reason: str | None


@router.post("/directory", status_code=201)
def submit(body: Application, user: Current, db: Database) -> Created:
    gate(body.kind)
    item, new = new_key(db, user, "listing", body.key, body)
    if new:
        area(db, user.city, body.district)
        publish(db, user, item, body.kind, title=body.title, body=body.body, media_id=body.media_id)
        db.execute(
            """INSERT INTO listing(id,district,organization,category,details) VALUES(%s,%s,%s,%s,%s)""",
            (
                item,
                body.district,
                safe_text(body.organization),
                body.category,
                safe_text(body.details),
            ),
        )
    return Created(id=item)


LIST = """SELECT l.*,p.title,p.body,p.kind,p.state,p.owner_id,p.owner_id=%s AS mine,
 p.media_id IS NOT NULL AS photo,CASE WHEN p.owner_id=%s THEN p.reason END AS reason,
 coalesce(l.verified_until>now() AND l.revoked_at IS NULL,false) AS verified
 FROM listing l JOIN publication p ON l.id=p.id JOIN account a ON a.id=p.owner_id
 WHERE a.city=%s AND NOT a.suspended AND NOT blocked(a.id,%s)
 AND (p.kind<>'product' OR %s) AND (p.owner_id=%s OR
    (p.state='published' AND l.verified_until>now() AND l.revoked_at IS NULL)) """


def listing_args(user: Member) -> tuple[object, ...]:
    return (user.id, user.id, user.city, user.id, settings().catalog, user.id)


def scoped(db: Conn, user: Member, item: UUID, *, lock: bool = False) -> Row:
    end = " AND l.id=%s FOR UPDATE OF p,l" if lock else " AND l.id=%s"
    r = first(db, sql(LIST, end), listing_args(user) + (item,))
    if not r:
        missing()
    return r


@router.get("/directory")
def directory(
    user: Current,
    db: Database,
    kind: ListingKind,
    category: ListingCategory | None = None,
    district: str | None = None,
    mine: bool = False,
    cursor: UUID | None = None,
    search: str = Query(default="", max_length=80),
) -> list[Listing]:
    gate(kind)
    return [
        Listing(**r)
        for r in rows(
            db,
            sql(
                LIST,
                """AND p.kind=%s
      AND (%s::text IS NULL OR l.district=%s) AND (%s::text IS NULL OR l.category=%s)
      AND ((%s AND p.owner_id=%s) OR (NOT %s AND p.state='published' AND l.verified_until>now() AND l.revoked_at IS NULL))
      AND position(lower(%s) in lower(p.title||' '||l.organization||' '||p.body))>0
      AND (%s::uuid IS NULL OR p.id>%s) ORDER BY p.id LIMIT 50""",
            ),
            listing_args(user)
            + (
                kind,
                district,
                district,
                category,
                category,
                mine,
                user.id,
                mine,
                search.strip(),
                cursor,
                cursor,
            ),
        )
    ]


@router.get("/directory/{item}")
def detail(item: UUID, user: Current, db: Database) -> Listing:
    return Listing(**scoped(db, user, item))


@router.get("/directory/{item}/image", response_class=Response)
def image(item: UUID, user: Current, db: Database) -> Response:
    scoped(db, user, item)
    row = first(
        db,
        "SELECT m.sealed FROM media m JOIN publication p ON p.media_id=m.id WHERE p.id=%s AND m.purpose='photo'",
        (item,),
    )
    if not row:
        missing()
    return image_response(row["sealed"])


@router.post("/directory/{item}/flag")
def flag(item: UUID, body: Concern, user: Current, db: Database) -> Ok:
    r = scoped(db, user, item)
    r["body"] = " ".join([r["organization"], r["details"], r["body"]])
    raise_concern(db, user, r, body)
    return Ok()


@router.put("/directory/{item}/availability")
def availability(item: UUID, body: Toggle, user: Current, db: Database) -> Ok:
    listing = scoped(db, user, item, lock=True)
    if not listing["mine"]:
        missing()
    if listing["state"] != "published" or not listing["verified"]:
        raise HTTPException(409, "conflict")
    db.execute("UPDATE listing SET available=%s WHERE id=%s", (body.enabled, item))
    return Ok()


def remove(db: Conn, item: UUID, reason: str) -> None:
    # The publication trigger closes pending interactions in this same transaction.
    active = rows(
        db,
        "SELECT id,requester,provider FROM service_request WHERE listing_id=%s AND state IN ('requested','accepted','performed')",
        (item,),
    )
    db.execute(
        "UPDATE publication SET state='closed',reason=%s,updated_at=now() WHERE id=%s",
        (reason, item),
    )
    db.execute("UPDATE listing SET available=false,revoked_at=now() WHERE id=%s", (item,))
    for req in active:
        notify(db, req["requester"], req["provider"], "request", req["id"], uuid4())


@router.post("/directory/{item}/close")
def close(item: UUID, user: Current, db: Database) -> Ok:
    listing = scoped(db, user, item, lock=True)
    own(db, user, item, listing["kind"])
    if listing["state"] != "closed":
        remove(db, item, "withdrawn")
    return Ok()


class ApplicationCard(Created):
    kind: ListingKind
    category: ListingCategory
    title: str
    body: str
    district: str
    organization: str
    details: str
    verified_until: datetime | None
    revision: int


@router.get("/staff/directory")
def checks(
    user: Current, db: Database, active: bool = False, cursor: UUID | None = None
) -> list[ApplicationCard]:
    require_staff(user, "admin")
    return [
        ApplicationCard(**r)
        for r in rows(
            db,
            """SELECT l.*,p.revision,p.title,p.body,p.kind FROM listing l JOIN publication p ON p.id=l.id
      JOIN account a ON a.id=p.owner_id WHERE p.owner_id<>%s AND NOT a.suspended
      AND p.state IN ('pending','published') AND l.revoked_at IS NULL
      AND (p.kind<>'product' OR %s) AND coalesce(l.verified_until>now(),false)=%s
      AND (%s::uuid IS NULL OR l.id>%s) ORDER BY l.id LIMIT 50""",
            (user.id, settings().catalog, active, cursor, cursor),
        )
    ]


class Verification(Input):
    revision: int = Field(ge=1)
    action: Literal["verify", "reject", "revoke"]
    reason: str = Field(min_length=3, max_length=240)
    check_ref: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{4,48}$")
    until: AwareDatetime | None = None


@router.post("/staff/directory/{item}/check")
def verify(item: UUID, body: Verification, user: Current, db: Database) -> Ok:
    require_staff(user, "admin")
    record = first(
        db,
        """SELECT p.kind,p.revision,p.state,coalesce(l.verified_until>now(),false) AS verified
    FROM publication p JOIN listing l ON p.id=l.id WHERE p.id=%s AND p.owner_id<>%s AND l.revoked_at IS NULL FOR UPDATE OF p,l""",
        (item, user.id),
    )
    if not record:
        missing()
    gate(record["kind"])
    if (
        record["revision"] != body.revision
        or record["state"] not in ("pending", "published")
        or (body.action == "revoke") != record["verified"]
    ):
        raise HTTPException(409, "stale")
    reason = safe_text(body.reason)
    if body.action == "verify":
        now = datetime.now(UTC)
        if (
            not body.check_ref
            or not body.until
            or not now < body.until <= now + timedelta(days=365)
        ):
            raise HTTPException(422, "invalid_input")
        db.execute(
            """UPDATE listing SET check_ref=%s,verified_by=%s,verified_until=%s WHERE id=%s""",
            (body.check_ref, user.id, body.until, item),
        )
        if record["state"] == "published":
            db.execute(
                "UPDATE publication SET state='pending',revision=revision+1,updated_at=now(),reviewed_at=NULL WHERE id=%s",
                (item,),
            )
    else:
        remove(db, item, reason)
    audit(db, user, "organization." + body.action, item, reason)
    return Ok()
