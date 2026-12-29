import os, secrets, io
from importlib import import_module
from datetime import datetime
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import (
    ForeignKey,
    UniqueConstraint,
    String,
    Text,
    Boolean,
    DateTime,
    select,
    or_,
    delete,
    func,
)
from sqlalchemy.orm import Session, Mapped, mapped_column
from PIL import Image, ImageOps, UnidentifiedImageError
from .db import Base, get_db
from .auth import User, current_user, require_admin, utcnow, live_flag

router = APIRouter(prefix="/api")
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", "./media"))


class Pet(Base):
    __tablename__ = "pets"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    species: Mapped[str] = mapped_column(String(8))
    breed: Mapped[str] = mapped_column(String(100))
    sex: Mapped[str] = mapped_column(String(8))
    age_months: Mapped[int]
    city: Mapped[str] = mapped_column(String(100))
    bio: Mapped[str] = mapped_column(Text, default="")
    breeding: Mapped[bool] = mapped_column(Boolean, default=False)
    health_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    vaccinated: Mapped[bool] = mapped_column(Boolean, default=False)
    pedigree: Mapped[bool] = mapped_column(Boolean, default=False)
    welfare_agreed: Mapped[bool] = mapped_column(Boolean, default=False)
    photo_key: Mapped[str | None] = mapped_column(String(100), unique=True)


class Swipe(Base):
    __tablename__ = "swipes"
    pet_id: Mapped[int] = mapped_column(
        ForeignKey("pets.id", ondelete="CASCADE"), primary_key=True
    )
    target_id: Mapped[int] = mapped_column(
        ForeignKey("pets.id", ondelete="CASCADE"), primary_key=True
    )
    action: Mapped[str] = mapped_column(String(4))


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (UniqueConstraint("pet_a", "pet_b"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    pet_a: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"))
    pet_b: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), index=True
    )
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class Block(Base):
    __tablename__ = "blocks"
    blocker_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    blocked_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    target_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="open")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


def is_blocked(db: Session, a: int, b: int) -> bool:
    return db.get(Block, (a, b)) is not None or db.get(Block, (b, a)) is not None


def active_owner(db, uid):
    u = db.get(User, uid)
    return u and not u.disabled


def eligible(p):
    return (
        p
        and p.breeding
        and p.health_checked
        and p.vaccinated
        and p.pedigree
        and p.welfare_agreed
        and 24 <= p.age_months <= 84
    )


def compatible(a, b):
    return (
        eligible(a)
        and eligible(b)
        and a.id != b.id
        and a.owner_id != b.owner_id
        and a.species == b.species
        and a.breed.casefold() == b.breed.casefold()
        and a.sex != b.sex
    )


def pet_json(p):
    return {
        k: getattr(p, k)
        for k in (
            "id",
            "owner_id",
            "name",
            "species",
            "breed",
            "sex",
            "age_months",
            "city",
            "bio",
            "breeding",
            "health_checked",
            "vaccinated",
            "pedigree",
            "welfare_agreed",
        )
    } | {"photo_url": f"/api/media/{p.photo_key}" if p.photo_key else None}


def own(db, u, pid):
    p = db.get(Pet, pid)
    if not p or p.owner_id != u.id:
        raise HTTPException(404, "Pet not found")
    return p


def lock_users(db, *ids):
    # The same deterministic row-lock order serializes swipes, blocks and sends.
    db.scalars(
        select(User)
        .where(User.id.in_(set(ids)))
        .order_by(User.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()


class PetInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)
    species: Literal["dog", "cat"]
    breed: str = Field(min_length=1, max_length=100)
    sex: Literal["male", "female"]
    age_months: int = Field(ge=0, le=360)
    city: str = Field(min_length=1, max_length=100)
    bio: str = Field(default="", max_length=2000)
    breeding: bool = False
    health_checked: bool = False
    vaccinated: bool = False
    pedigree: bool = False
    welfare_agreed: bool = False


class PetEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=80)
    species: Literal["dog", "cat"] | None = None
    breed: str | None = Field(default=None, min_length=1, max_length=100)
    sex: Literal["male", "female"] | None = None
    age_months: int | None = Field(default=None, ge=0, le=360)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    bio: str | None = Field(default=None, max_length=2000)
    breeding: bool | None = None
    health_checked: bool | None = None
    vaccinated: bool | None = None
    pedigree: bool | None = None
    welfare_agreed: bool | None = None


@router.get("/pets")
def pets(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [
        pet_json(p)
        for p in db.scalars(select(Pet).where(Pet.owner_id == u.id).order_by(Pet.id))
    ]


@router.post("/pets", status_code=201)
def new_pet(
    data: PetInput, u: User = Depends(current_user), db: Session = Depends(get_db)
):
    lock_users(db, u.id)
    if (
        db.scalar(select(func.count()).select_from(Pet).where(Pet.owner_id == u.id))
        >= 20
    ):
        raise HTTPException(422, "Pet profile limit reached")
    p = Pet(owner_id=u.id, **data.model_dump())
    db.add(p)
    db.commit()
    return pet_json(p)


@router.get("/pets/{pid}")
def pet(pid: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Pet, pid)
    if not p or (
        p.owner_id != u.id
        and (
            not live_flag("BREEDING_MATCH_ENABLED")
            or not eligible(p)
            or is_blocked(db, u.id, p.owner_id)
            or not active_owner(db, p.owner_id)
        )
    ):
        raise HTTPException(404, "Pet not found")
    return pet_json(p)


@router.patch("/pets/{pid}")
def edit_pet(
    pid: int,
    data: PetEdit,
    u: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    lock_users(db, u.id)
    p = own(db, u, pid)
    for k, v in data.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(p, k, v)
    db.commit()
    return pet_json(p)


def remove_file(key):
    if key:
        (MEDIA_ROOT / key).unlink(missing_ok=True)


@router.delete("/pets/{pid}", status_code=204)
def delete_pet(
    pid: int, u: User = Depends(current_user), db: Session = Depends(get_db)
):
    lock_users(db, u.id)
    p = own(db, u, pid)
    key = p.photo_key
    db.delete(p)
    db.commit()
    remove_file(key)


@router.post("/pets/{pid}/photo")
def photo(
    pid: int,
    file: UploadFile = File(),
    u: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    lock_users(db, u.id)
    p = own(db, u, pid)
    raw = file.file.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(413, "Image too large")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if (
                im.format not in {"JPEG", "PNG", "WEBP"}
                or im.width * im.height > 12_000_000
                or getattr(im, "n_frames", 1) != 1
            ):
                raise ValueError()
            im.load()
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((1600, 1600))
            buffer = io.BytesIO()
            im.save(buffer, "JPEG", quality=85)
    except (UnidentifiedImageError, ValueError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, "Invalid static image")
    MEDIA_ROOT.mkdir(exist_ok=True, parents=True)
    key = secrets.token_hex(24) + ".jpg"
    old = p.photo_key
    with (MEDIA_ROOT / key).open("xb") as f:
        f.write(buffer.getvalue())
    p.photo_key = key
    try:
        db.commit()
    except BaseException:
        remove_file(key)
        raise
    remove_file(old)
    return pet_json(p)


@router.get("/media/{key}")
def media(key: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if (
        len(key) != 52
        or not key.endswith(".jpg")
        or any(c not in "0123456789abcdef" for c in key[:-4])
    ):
        raise HTTPException(404, "Image not found")
    p = db.scalar(select(Pet).where(Pet.photo_key == key))
    if not p or (
        p.owner_id != u.id
        and (
            not live_flag("BREEDING_MATCH_ENABLED")
            or not eligible(p)
            or is_blocked(db, u.id, p.owner_id)
            or not active_owner(db, p.owner_id)
        )
    ):
        raise HTTPException(404, "Image not found")
    if not (MEDIA_ROOT / key).is_file():
        raise HTTPException(404, "Image not found")
    return FileResponse(
        MEDIA_ROOT / key,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/discovery")
def discovery(
    pet_id: int,
    city: str | None = None,
    breed: str | None = None,
    after: int = 0,
    u: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if not live_flag("BREEDING_MATCH_ENABLED"):
        raise HTTPException(503, "Matching is not open yet")
    p = own(db, u, pet_id)
    if not eligible(p):
        raise HTTPException(
            422,
            "Breeding checklist must be completed; veterinary approval is still required",
        )
    q = (
        select(Pet)
        .where(
            Pet.owner_id != u.id,
            Pet.id > after,
            Pet.species == p.species,
            Pet.sex != p.sex,
            Pet.breeding == True,
            Pet.health_checked == True,
            Pet.vaccinated == True,
            Pet.pedigree == True,
            Pet.welfare_agreed == True,
            Pet.age_months.between(24, 84),
        )
        .order_by(Pet.id)
    )
    if city:
        q = q.where(Pet.city == city)
    if breed:
        q = q.where(Pet.breed == breed)
    out = []
    for t in db.scalars(q):
        if (
            compatible(p, t)
            and active_owner(db, t.owner_id)
            and not is_blocked(db, u.id, t.owner_id)
            and not db.get(Swipe, (p.id, t.id))
        ):
            out.append(pet_json(t))
        if len(out) >= 50:
            break
    return out


class SwipeInput(BaseModel):
    pet_id: int
    target_id: int
    action: Literal["like", "pass"]


@router.post("/swipes")
def swipe(
    data: SwipeInput, u: User = Depends(current_user), db: Session = Depends(get_db)
):
    if not live_flag("BREEDING_MATCH_ENABLED"):
        raise HTTPException(503, "Matching is not open yet")
    p = own(db, u, data.pet_id)
    t = db.get(Pet, data.target_id)
    if not t:
        raise HTTPException(404, "Target unavailable")
    lock_users(db, p.owner_id, t.owner_id)
    db.refresh(p)
    db.refresh(t)
    if (
        not compatible(p, t)
        or not active_owner(db, t.owner_id)
        or is_blocked(db, u.id, t.owner_id)
    ):
        raise HTTPException(422, "Target unavailable")
    a, b = sorted((p.id, t.id))
    m = db.scalar(select(Match).where(Match.pet_a == a, Match.pet_b == b))
    s = db.get(Swipe, (p.id, t.id))
    if s and s.action != data.action:
        raise HTTPException(409, "Swipe already recorded")
    if not s:
        db.add(Swipe(pet_id=p.id, target_id=t.id, action=data.action))
    r = db.get(Swipe, (t.id, p.id))
    if not m and data.action == "like" and r and r.action == "like":
        m = Match(pet_a=a, pet_b=b)
        db.add(m)
        db.flush()
    db.commit()
    return {"match_id": m.id if m else None}


def match_parts(db, u, m):
    a, b = db.get(Pet, m.pet_a), db.get(Pet, m.pet_b)
    if not a or not b:
        return None
    if a.owner_id == u.id:
        return a, b
    if b.owner_id == u.id:
        return b, a
    return None


def accessible_match(db, u, mid, lock=False):
    m = db.get(Match, mid)
    parts = match_parts(db, u, m) if m else None
    if not parts:
        raise HTTPException(404, "Match unavailable")
    a, b = parts
    if lock:
        lock_users(db, a.owner_id, b.owner_id)
    if is_blocked(db, u.id, b.owner_id) or not active_owner(db, b.owner_id):
        raise HTTPException(404, "Match unavailable")
    return m, a, b


@router.get("/matches")
def matches(u: User = Depends(current_user), db: Session = Depends(get_db)):
    owned = select(Pet.id).where(Pet.owner_id == u.id)
    out = []
    for m in db.scalars(
        select(Match)
        .where(or_(Match.pet_a.in_(owned), Match.pet_b.in_(owned)))
        .order_by(Match.id.desc())
        .limit(100)
    ):
        parts = match_parts(db, u, m)
        if (
            parts
            and not is_blocked(db, u.id, parts[1].owner_id)
            and active_owner(db, parts[1].owner_id)
        ):
            out.append(
                {
                    "id": m.id,
                    "pet": pet_json(parts[0]),
                    "other_pet": pet_json(parts[1]),
                    "created_at": m.created_at,
                }
            )
    return out


class MessageInput(BaseModel):
    text: str = Field(min_length=1, max_length=3000)
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


def message_json(m):
    return {
        "id": m.id,
        "sender_id": m.sender_id,
        "text": m.text,
        "created_at": m.created_at,
    }


@router.get("/matches/{mid}/messages")
def messages(
    mid: int,
    after: int = 0,
    u: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    accessible_match(db, u, mid)
    return [
        message_json(x)
        for x in db.scalars(
            select(Message)
            .where(Message.match_id == mid, Message.id > after)
            .order_by(Message.id)
            .limit(100)
        )
    ]


@router.post("/matches/{mid}/messages", status_code=201)
def send(
    mid: int,
    data: MessageInput,
    u: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    accessible_match(db, u, mid, True)
    from datetime import timedelta

    if (
        db.scalar(
            select(func.count())
            .select_from(Message)
            .where(
                Message.sender_id == u.id,
                Message.created_at >= utcnow() - timedelta(minutes=1),
            )
        )
        >= 25
    ):
        raise HTTPException(429, "Too many messages")
    m = Message(match_id=mid, sender_id=u.id, text=data.text)
    db.add(m)
    db.commit()
    return message_json(m)


@router.post("/blocks/{uid}", status_code=204)
def block(uid: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if uid == u.id or not db.get(User, uid):
        raise HTTPException(422, "Invalid user")
    lock_users(db, u.id, uid)
    if not db.get(Block, (u.id, uid)):
        db.add(Block(blocker_id=u.id, blocked_id=uid))
    db.commit()


@router.delete("/blocks/{uid}", status_code=204)
def unblock(uid: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    lock_users(db, u.id, uid)
    db.execute(delete(Block).where(Block.blocker_id == u.id, Block.blocked_id == uid))
    db.commit()


class ReportIn(BaseModel):
    target_user_id: int
    reason: str = Field(min_length=5, max_length=1000)


@router.post("/reports", status_code=201)
def report(
    data: ReportIn, u: User = Depends(current_user), db: Session = Depends(get_db)
):
    if data.target_user_id == u.id or not db.get(User, data.target_user_id):
        raise HTTPException(422, "Invalid target")
    r = Report(reporter_id=u.id, target_user_id=data.target_user_id, reason=data.reason)
    db.add(r)
    db.commit()
    return {"id": r.id, "status": r.status}


@router.get("/admin/reports")
def reports(u: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [
        {
            "id": r.id,
            "reporter_id": r.reporter_id,
            "target_user_id": r.target_user_id,
            "reason": r.reason,
            "status": r.status,
        }
        for r in db.scalars(select(Report).order_by(Report.id.desc()).limit(100))
    ]


class Resolution(BaseModel):
    status: Literal["resolved", "dismissed"]


@router.patch("/admin/reports/{rid}")
def resolve(
    rid: int,
    data: Resolution,
    u: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    r = db.get(Report, rid)
    if not r:
        raise HTTPException(404, "Not found")
    r.status = data.status
    db.commit()
    return {"id": r.id, "status": r.status}


@router.get("/me/export")
def export(u: User = Depends(current_user), db: Session = Depends(get_db)):
    data = {
        "profile": {
            "id": u.id,
            "name": u.name,
            "city": u.city,
            "email": u.email,
            "telegram_id": u.telegram_id,
        },
        "pets": pets(u, db),
        "sent_messages": [
            message_json(m)
            for m in db.scalars(select(Message).where(Message.sender_id == u.id))
        ],
        "blocked_users": [
            x.blocked_id
            for x in db.scalars(select(Block).where(Block.blocker_id == u.id))
        ],
    }
    for name in ("social", "billing"):
        try:
            module = import_module("app." + name)
        except ModuleNotFoundError as exc:
            if exc.name != "app." + name:
                raise
            continue
        if hasattr(module, "export_user"):
            data[name] = module.export_user(db, u.id)
    return data


@router.delete("/me", status_code=204)
def delete_account(u: User = Depends(current_user), db: Session = Depends(get_db)):
    lock_users(db, u.id)
    keys = [p.photo_key for p in db.scalars(select(Pet).where(Pet.owner_id == u.id))]
    db.delete(u)
    db.commit()
    for key in keys:
        remove_file(key)
