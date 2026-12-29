"""Moderated community domain. Coarse location, no live tracking or payments."""

from datetime import datetime, timezone, timedelta
from io import BytesIO
from PIL import Image, ImageOps, UnidentifiedImageError
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile, File
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    select,
    or_,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, Session
from sqlalchemy.exc import IntegrityError
from app.db import Base, get_db
from app.auth import User, current_user, require_admin
from app.core import is_blocked

router = APIRouter(prefix="/api/community", tags=["community"])


def now():
    return datetime.now(timezone.utc)


def utc(dt):
    return (
        dt.replace(tzinfo=timezone.utc)
        if dt.tzinfo is None
        else dt.astimezone(timezone.utc)
    )


class Entry(Base):
    __tablename__ = "community_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(24), index=True)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("community_entries.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(160), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(String(100), default="", index=True)
    district: Mapped[str] = mapped_column(String(120), default="")
    breed: Mapped[str] = mapped_column(String(100), default="")
    pet_name: Mapped[str] = mapped_column(String(100), default="")
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    photo: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True, deferred=True
    )
    has_photo: Mapped[bool] = mapped_column(Boolean, default=False)
    review_reason: Mapped[str] = mapped_column(String(500), default="")
    reviewer_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class Action(Base):
    __tablename__ = "community_actions"
    __table_args__ = (
        UniqueConstraint("owner_id", "entry_id", "kind", name="uq_community_action"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("community_entries.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Report(Base):
    __tablename__ = "community_reports"
    __table_args__ = (
        UniqueConstraint("reporter_id", "entry_id", name="uq_community_report"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("community_entries.id", ondelete="CASCADE"), index=True
    )
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Body(Input):
    body: str = Field(min_length=1, max_length=4000)


class Feed(Body):
    kind: Literal["post", "story", "question"] = "post"
    city: str = Field(min_length=1, max_length=100)
    group_id: int | None = Field(default=None, gt=0)


class Toggle(Input):
    active: bool


class Group(Input):
    name: str = Field(min_length=2, max_length=160)
    kind: Literal["city", "breed"]
    city: str = Field(min_length=1, max_length=100)
    breed: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def verify(self):
        if self.kind == "breed" and not self.breed:
            raise ValueError("Breed required")
        return self


class Location(Input):
    district: str = Field(min_length=1, max_length=120)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def paired(self):
        if (self.lat is None) != (self.lon is None):
            raise ValueError("Both coordinates required")
        return self


class Lost(Location):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=1, max_length=4000)
    city: str = Field(min_length=1, max_length=100)
    pet_name: str = Field(min_length=1, max_length=100)


class Sighting(Location):
    description: str = Field(min_length=1, max_length=4000)


class LostPatch(Input):
    status: Literal["resolved", "open"]


class Directory(Location):
    kind: Literal["place", "service", "shelter", "event", "shop", "product"]
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=1, max_length=4000)
    city: str = Field(min_length=1, max_length=100)
    parent_id: int | None = Field(default=None, gt=0)


class Walk(Location):
    title: str = Field(min_length=2, max_length=160)
    city: str = Field(min_length=1, max_length=100)
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def verify(self):
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("Timezone required")
        if (
            not now() - timedelta(minutes=5)
            <= self.starts_at
            <= now() + timedelta(days=7)
        ):
            raise ValueError("Start within next 7 days")
        if not self.starts_at < self.ends_at <= self.starts_at + timedelta(hours=6):
            raise ValueError("Duration <=6 hours")
        return self


class Edit(Input):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    body: str | None = Field(default=None, min_length=1, max_length=4000)

    @model_validator(mode="after")
    def check(self):
        if self.title is None and self.body is None:
            raise ValueError("No change")
        return self


class Reporting(Input):
    kind: str = Field(min_length=1, max_length=24)
    target_id: int = Field(gt=0)
    reason: str = Field(min_length=5, max_length=500)


class Review(Input):
    status: Literal["approved", "rejected"]
    reason: str = Field(min_length=3, max_length=500)


FEEDS = ("post", "story", "question")
GROUPS = ("city", "breed")
DIRECTORY = ("place", "service", "shelter", "event", "shop", "product")


def coarse(data):
    return {
        "lat": round(data.lat, 2) if data.lat is not None else None,
        "lon": round(data.lon, 2) if data.lon is not None else None,
    }


def relation(db, user, entry, kind):
    return db.scalar(
        select(Action).where(
            Action.owner_id == user, Action.entry_id == entry, Action.kind == kind
        )
    )


def groupmember(db, user, e):
    return e.owner_id == user or relation(db, user, e.id, "membership") is not None


def visible(db, user, e):
    if e is None or is_blocked(db, user.id, e.owner_id):
        return False
    owner = db.get(User, e.owner_id)
    if owner is None or owner.disabled:
        return False
    if e.kind == "sighting":
        lost = db.get(Entry, e.parent_id)
        if (
            lost is None
            or (user.id not in (e.owner_id, lost.owner_id))
            or is_blocked(db, user.id, lost.owner_id)
        ):
            return False
        if user.id == lost.owner_id and e.status == "rejected":
            return False
    elif e.status != "approved" and e.owner_id != user.id:
        return False
    if (
        e.kind == "story"
        and e.owner_id != user.id
        and utc(e.created_at) + timedelta(hours=24) < now()
    ):
        return False
    if e.kind == "walk" and e.ends_at is not None and utc(e.ends_at) < now():
        return False
    if e.parent_id:
        parent = db.get(Entry, e.parent_id)
        if parent is None or not visible(db, user, parent):
            return False
        if parent.kind in GROUPS and not groupmember(db, user.id, parent):
            return False
    return True


def get(db, user, i, kinds):
    e = db.get(Entry, i)
    if not e or e.kind not in kinds or not visible(db, user, e):
        raise HTTPException(404, "Not found")
    return e


def present(db, user, e):
    owner = db.get(User, e.owner_id)
    result = {
        "id": e.id,
        "owner_id": e.owner_id,
        "author_id": e.owner_id,
        "author_name": owner.name if owner else "Deleted",
        "kind": e.kind,
        "title": e.title,
        "name": e.title,
        "body": e.body,
        "description": e.body,
        "city": e.city,
        "district": e.district,
        "breed": e.breed,
        "pet_name": e.pet_name,
        "parent_id": e.parent_id,
        "group_id": e.parent_id if e.kind in FEEDS else None,
        "lat": e.lat,
        "lon": e.lon,
        "status": "resolved"
        if e.resolved
        else ("open" if e.kind == "lost" and e.status == "approved" else e.status),
        "moderation_status": e.status,
        "starts_at": e.starts_at,
        "ends_at": e.ends_at,
        "created_at": e.created_at,
        "mine": user.id == e.owner_id,
    }
    for kind, key in [
        ("reaction", "reacted"),
        ("bookmark", "bookmarked"),
        ("membership", "joined"),
        ("join", "joined"),
    ]:
        if (
            kind == "membership"
            and e.kind not in GROUPS
            or kind == "join"
            and e.kind != "walk"
        ):
            continue
        result[key] = relation(db, user.id, e.id, kind) is not None or (
            kind == "membership" and e.owner_id == user.id
        )
    result["photo_url"] = (
        f"/api/community/entries/{e.id}/photo" if e.has_photo else None
    )
    result["likes"] = db.scalar(
        select(func.count())
        .select_from(Action)
        .where(Action.entry_id == e.id, Action.kind == "reaction")
    )
    return result


def page(db, user, stmt, limit, before):
    if before:
        stmt = stmt.where(Entry.id < before)
    # Limit scan per request; continuation advances through hidden rows.
    rows = db.scalars(stmt.order_by(Entry.id.desc()).limit(limit)).all()
    return {
        "items": [present(db, user, e) for e in rows if visible(db, user, e)],
        "next_before": rows[-1].id if len(rows) == limit else None,
    }


def create(db, user, kind, **kw):
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    recent = db.scalar(
        select(func.count())
        .select_from(Entry)
        .where(
            Entry.owner_id == user.id, Entry.created_at > now() - timedelta(minutes=10)
        )
    )
    if recent >= 30:
        raise HTTPException(429, "Submission limit")
    e = Entry(
        owner_id=user.id,
        kind=kind,
        status="approved" if kind in ("comment", "message") else "pending",
        **kw,
    )
    db.add(e)
    db.commit()
    db.refresh(e)
    return present(db, user, e)


def toggle(db, user, e, kind, on):
    r = relation(db, user.id, e.id, kind)
    try:
        if on and not r:
            db.add(Action(owner_id=user.id, entry_id=e.id, kind=kind))
        elif not on and r:
            db.delete(r)
        db.commit()
    except IntegrityError:
        db.rollback()
        if not on or not relation(db, user.id, e.id, kind):
            raise
    return {"active": relation(db, user.id, e.id, kind) is not None}


def listings(kinds, city=None):
    stmt = select(Entry).where(Entry.kind.in_(kinds))
    if city:
        stmt = stmt.where(Entry.city == city)
    return stmt


@router.get("/feed")
def feed(
    city: str | None = None,
    group_id: int | None = None,
    limit: int = Query(20, ge=1, le=50),
    before: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    stmt = listings(FEEDS, city).where(Entry.parent_id == group_id)
    if group_id is not None:
        g = get(db, user, group_id, GROUPS)
        if not groupmember(db, user.id, g):
            raise HTTPException(403, "Membership required")
    return page(db, user, stmt, limit, before)


@router.post("/feed", status_code=201)
def post_feed(
    data: Feed, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    if data.group_id:
        g = get(db, user, data.group_id, GROUPS)
        if not groupmember(db, user.id, g):
            raise HTTPException(403, "Membership required")
    return create(
        db, user, data.kind, body=data.body, city=data.city, parent_id=data.group_id
    )


@router.get("/feed/{id}/comments")
def comments(
    id: int,
    limit: int = Query(20, ge=1, le=50),
    before: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    get(db, user, id, FEEDS)
    return page(
        db, user, listings(("comment",)).where(Entry.parent_id == id), limit, before
    )


@router.post("/feed/{id}/comments", status_code=201)
def comment(
    id: int,
    data: Body,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    e = get(db, user, id, FEEDS)
    return create(db, user, "comment", body=data.body, parent_id=e.id, city=e.city)


@router.put("/feed/{id}/reaction")
def reaction(
    id: int,
    data: Toggle,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return toggle(db, user, get(db, user, id, FEEDS), "reaction", data.active)


@router.put("/feed/{id}/bookmark")
def bookmark(
    id: int,
    data: Toggle,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return toggle(db, user, get(db, user, id, FEEDS), "bookmark", data.active)


@router.get("/bookmarks")
def bookmarks(
    limit: int = Query(20, ge=1, le=50),
    before: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    stmt = (
        listings(FEEDS)
        .join(Action, Action.entry_id == Entry.id)
        .where(Action.owner_id == user.id, Action.kind == "bookmark")
    )
    return page(db, user, stmt, limit, before)


@router.get("/groups")
def groups(
    city: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    before: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return page(db, user, listings(GROUPS, city), limit, before)


@router.post("/groups", status_code=201)
def group(
    data: Group, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    return create(
        db, user, data.kind, title=data.name, city=data.city, breed=data.breed or ""
    )


@router.put("/groups/{id}/membership")
def membership(
    id: int,
    data: Toggle,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    g = get(db, user, id, GROUPS)
    if g.status != "approved":
        raise HTTPException(409, "Awaiting moderation")
    return toggle(db, user, g, "membership", data.active)


def member_group(db, user, id):
    g = get(db, user, id, GROUPS)
    if not groupmember(db, user.id, g):
        raise HTTPException(403, "Membership required")
    return g


@router.get("/groups/{id}/messages")
def messages(
    id: int,
    limit: int = Query(20, ge=1, le=50),
    before: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    member_group(db, user, id)
    return page(
        db, user, listings(("message",)).where(Entry.parent_id == id), limit, before
    )


@router.post("/groups/{id}/messages", status_code=201)
def message(
    id: int,
    data: Body,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    g = member_group(db, user, id)
    return create(db, user, "message", body=data.body, city=g.city, parent_id=id)


@router.get("/lost")
def lost_list(
    city: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    before: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return page(db, user, listings(("lost",), city), limit, before)


@router.post("/lost", status_code=201)
def lost(data: Lost, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return create(
        db,
        user,
        "lost",
        title=data.title,
        body=data.description,
        city=data.city,
        district=data.district,
        pet_name=data.pet_name,
        **coarse(data),
    )


@router.post("/lost/{id}/sightings", status_code=201)
def sighting(
    id: int,
    data: Sighting,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    e = get(db, user, id, ("lost",))
    if e.resolved:
        raise HTTPException(409, "Report resolved")
    return create(
        db,
        user,
        "sighting",
        body=data.description,
        city=e.city,
        district=data.district,
        parent_id=id,
        **coarse(data),
    )


@router.get("/lost/{id}/sightings")
def sightings(
    id: int,
    limit: int = Query(20, ge=1, le=50),
    before: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    e = get(db, user, id, ("lost",))
    if e.owner_id != user.id:
        raise HTTPException(404, "Not found")
    return page(
        db, user, listings(("sighting",)).where(Entry.parent_id == id), limit, before
    )


@router.patch("/lost/{id}")
def resolve(
    id: int,
    data: LostPatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    e = get(db, user, id, ("lost",))
    if e.owner_id != user.id:
        raise HTTPException(404, "Not found")
    e.resolved = data.status == "resolved"
    db.commit()
    return present(db, user, e)


@router.get("/directory")
def directory(
    kind: Literal["place", "service", "shelter", "event", "shop", "product"]
    | None = None,
    city: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    before: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return page(db, user, listings((kind,) if kind else DIRECTORY, city), limit, before)


@router.post("/directory", status_code=201)
def add_directory(
    data: Directory, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    if data.kind == "product":
        if not data.parent_id:
            raise HTTPException(422, "Shop required")
        shop = get(db, user, data.parent_id, ("shop",))
        if shop.owner_id != user.id:
            raise HTTPException(403, "Shop owner required")
    elif data.parent_id:
        raise HTTPException(422, "Parent valid only for product")
    return create(
        db,
        user,
        data.kind,
        title=data.title,
        body=data.description,
        city=data.city,
        district=data.district,
        parent_id=data.parent_id,
        **coarse(data),
    )


@router.post("/directory/{id}/inquiries")
def inquiry(
    id: int,
    data: Body,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    get(db, user, id, DIRECTORY)
    raise HTTPException(503, "Commercial inquiries disabled pending operator approval")


@router.get("/walks")
def walks(
    city: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    before: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return page(
        db, user, listings(("walk",), city).where(Entry.ends_at > now()), limit, before
    )


@router.post("/walks", status_code=201)
def walk(data: Walk, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return create(
        db,
        user,
        "walk",
        title=data.title,
        city=data.city,
        district=data.district,
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        **coarse(data),
    )


@router.put("/walks/{id}/join")
def join(
    id: int,
    data: Toggle,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    w = get(db, user, id, ("walk",))
    if w.status != "approved":
        raise HTTPException(409, "Awaiting moderation")
    return toggle(db, user, w, "join", data.active)


@router.delete("/walks/{id}", status_code=204)
def cancel(id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    w = get(db, user, id, ("walk",))
    if w.owner_id != user.id:
        raise HTTPException(404, "Not found")
    db.delete(w)
    db.commit()
    return Response(status_code=204)


@router.post("/reports", status_code=201)
def report(
    data: Reporting, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    get(db, user, data.target_id, (data.kind,))
    db.add(Report(reporter_id=user.id, entry_id=data.target_id, reason=data.reason))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Already reported")
    return {"accepted": True}


@router.get("/admin/review")
def review_list(
    limit: int = Query(20, ge=1, le=50),
    before: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    stmt = select(Entry).where(
        or_(
            Entry.status == "pending",
            Entry.id.in_(select(Report.entry_id).where(Report.status == "pending")),
        )
    )
    if before:
        stmt = stmt.where(Entry.id < before)
    rows = db.scalars(stmt.order_by(Entry.id.desc()).limit(limit)).all()
    return {
        "items": [
            {
                **present(db, user, e),
                "reports": [
                    {"id": r.id, "reason": r.reason}
                    for r in db.scalars(
                        select(Report).where(
                            Report.entry_id == e.id, Report.status == "pending"
                        )
                    ).all()
                ],
            }
            for e in rows
        ],
        "next_before": rows[-1].id if len(rows) == limit else None,
    }


@router.patch("/admin/review/{kind}/{id}")
def review(
    kind: str,
    id: int,
    data: Review,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    e = db.get(Entry, id)
    if not e or e.kind != kind:
        raise HTTPException(404, "Not found")
    e.status = data.status
    e.review_reason = data.reason
    e.reviewer_id = user.id
    for r in db.scalars(
        select(Report).where(Report.entry_id == id, Report.status == "pending")
    ).all():
        r.status = "closed"
    db.commit()
    return present(db, user, e)


def export_user(db: Session, uid: int):
    """Subject-owned records only; omit information about other users."""
    rows = db.scalars(
        select(Entry).where(Entry.owner_id == uid).order_by(Entry.id)
    ).all()
    return {
        "entries": [
            {
                col.name: getattr(e, col.name)
                for col in Entry.__table__.columns
                if col.name not in ("reviewer_id", "review_reason", "photo")
            }
            for e in rows
        ],
        "actions": [
            {"entry_id": a.entry_id, "kind": a.kind, "created_at": a.created_at}
            for a in db.scalars(select(Action).where(Action.owner_id == uid)).all()
        ],
        "reports": [
            {
                "entry_id": r.entry_id,
                "reason": r.reason,
                "status": r.status,
                "created_at": r.created_at,
            }
            for r in db.scalars(select(Report).where(Report.reporter_id == uid)).all()
        ],
    }


@router.patch("/entries/{id}")
def edit_entry(
    id: int,
    data: Edit,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    e = db.get(Entry, id)
    if not e or e.owner_id != user.id:
        raise HTTPException(404, "Not found")
    if data.title is not None:
        if e.kind in ("comment", "message", "sighting"):
            raise HTTPException(422, "Title not supported")
        e.title = data.title
    if data.body is not None:
        e.body = data.body
    if e.kind not in ("comment", "message"):
        e.status = "pending"
    else:
        e.status = "approved" if e.status != "rejected" else "pending"
    e.review_reason = ""
    e.reviewer_id = None
    db.commit()
    return present(db, user, e)


@router.delete("/entries/{id}", status_code=204)
def delete_entry(
    id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    e = db.get(Entry, id)
    if not e or e.owner_id != user.id:
        raise HTTPException(404, "Not found")
    db.delete(e)
    db.commit()
    return Response(status_code=204)


@router.post("/entries/{id}/photo")
def upload_photo(
    id: int,
    file: UploadFile = File(),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    e = db.get(Entry, id)
    if not e or e.owner_id != user.id or e.kind not in (*FEEDS, "lost"):
        raise HTTPException(404, "Not found")
    raw = file.file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "Image too large")
    try:
        with Image.open(BytesIO(raw)) as im:
            if (
                im.width * im.height > 16_000_000
                or getattr(im, "n_frames", 1) != 1
                or im.format not in ("JPEG", "PNG", "WEBP")
            ):
                raise ValueError()
            clean = ImageOps.exif_transpose(im).convert("RGB")
            clean.thumbnail((1280, 1280))
            out = BytesIO()
            clean.save(out, "JPEG", quality=82, optimize=True)
            payload = out.getvalue()
            if len(payload) > 1_000_000:
                raise ValueError()
    except (UnidentifiedImageError, Image.DecompressionBombError, ValueError, OSError):
        raise HTTPException(422, "Invalid static image")
    e.photo = payload
    e.has_photo = True
    e.status = "pending"
    db.commit()
    return present(db, user, e)


@router.get("/entries/{id}/photo")
def entry_photo(
    id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    e = get(db, user, id, (*FEEDS, "lost"))
    if not e.photo:
        raise HTTPException(404, "Not found")
    return Response(
        e.photo,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
