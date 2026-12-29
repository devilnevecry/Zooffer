from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field, StrictBool, field_validator

from .auth import Current, Member, consent
from .base import Input, Ok, Species
from .config import settings
from .content import State, missing, new_key, own, publish, revise
from .db import Conn, Database, Row, first, one, rows

router = APIRouter()
type Sex = Literal["male", "female", "unknown"]
type Size = Literal["small", "medium", "large"]
type Goal = Literal["friendship", "breeding"]


class Details(Input):
    name: str = Field(min_length=1, max_length=40)
    species: Species
    breed: str = Field(min_length=1, max_length=60)
    sex: Sex
    born: date
    size: Size
    intact: StrictBool
    friendship: StrictBool
    breeding: StrictBool
    notes: str = Field(max_length=500, default="")
    media_id: UUID | None = None

    @field_validator("born")
    @classmethod
    def validate_birth(cls, v: date) -> date:
        if v > datetime.now(UTC).date() or v.year < 1900:
            raise ValueError("birth")
        return v


class Create(Details):
    key: UUID


class Update(Details):
    revision: int = Field(gt=0)


class MyPet(Details):
    id: UUID
    revision: int
    state: State
    reason: str | None
    age_months: int
    policy: UUID | None
    required_checks: list[str]
    proof_id: UUID | None
    proof_status: str | None
    proof_reason: str | None
    proof_expires: datetime | None
    exclusions: list[str]


def months(born: date, on: date) -> int:
    return (on.year - born.year) * 12 + on.month - born.month - int(on.day < born.day)


def exclusion(row: Row, goal: Goal) -> list[str]:
    reasons = []
    if row["state"] != "published":
        reasons.append("pending_review" if row["state"] == "pending" else "not_public")
    if not row[goal]:
        reasons.append("consent")
    if goal == "breeding":
        if not settings().breeding:
            reasons.append("disabled")
        if not row["intact"] or row["sex"] == "unknown":
            reasons.append("reproductive_status")
        if not row["policy"]:
            reasons.append("policy")
        else:
            if not row["min_months"] <= row["age_months"] <= row["max_months"]:
                reasons.append("age")
            if not row["proof_valid"]:
                reasons.append("proof")
    return reasons


PET_SELECT = """SELECT p.*,u.owner_id,u.title AS name,u.body AS notes,u.media_id,u.state,u.reason,u.revision,
    a.city,a.district,a.suspended,w.id AS policy,w.min_months,w.max_months,
    COALESCE(w.required_checks,'{}') AS required_checks,pr.id AS proof_id,pr.status AS proof_status,
    pr.reason AS proof_reason,pr.expires AS proof_expires,pr.lineage_hashes,
    (pr.status='verified' AND pr.expires>now() AND pr.checks @> w.required_checks
      AND cardinality(pr.lineage_hashes)>0) AS proof_valid
    FROM pet p JOIN publication u ON u.id=p.id JOIN account a ON a.id=u.owner_id
    LEFT JOIN welfare_policy w ON w.breed=p.breed AND w.revoked_at IS NULL AND w.expires>now()
    LEFT JOIN LATERAL (SELECT * FROM proof WHERE pet_id=p.id AND policy_id=w.id
        AND revision=u.revision AND status<>'revoked' ORDER BY created_at DESC,id LIMIT 1) pr ON true """


def prepare(row: Row) -> Row:
    row["age_months"] = months(row["born"], datetime.now(UTC).date())
    row["exclusions"] = exclusion(row, "breeding")
    return row


def get_pet(db: Conn, item: UUID, owner_id: UUID | None = None) -> Row:
    data = first(db, PET_SELECT + " WHERE p.id=%s", (item,))
    if not data or (owner_id is not None and data["owner_id"] != owner_id):
        missing()
    return prepare(data)


def private(row: Row) -> MyPet:
    return MyPet.model_validate({key: row[key] for key in MyPet.model_fields})


@router.get("/pets")
def my_pets(user: Current, db: Database) -> list[MyPet]:
    return [
        private(prepare(r))
        for r in rows(
            db, PET_SELECT + " WHERE u.owner_id=%s ORDER BY u.created_at,p.id LIMIT 50", (user.id,)
        )
    ]


@router.get("/pets/{item}")
def pet_detail(item: UUID, user: Current, db: Database) -> MyPet:
    return private(get_pet(db, item, user.id))


def details(db: Conn, user: Member, item: UUID, body: Details) -> None:
    if not first(db, "SELECT 1 FROM breed WHERE id=%s AND species=%s", (body.breed, body.species)):
        raise HTTPException(422, "breed_mismatch")
    if body.breeding and not settings().breeding:
        raise HTTPException(403, "breeding_disabled")
    db.execute(
        """INSERT INTO pet(id,species,breed,sex,born,size,intact,friendship,breeding)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT(id) DO UPDATE SET species=excluded.species,breed=excluded.breed,
        sex=excluded.sex,born=excluded.born,size=excluded.size,intact=excluded.intact,
        friendship=excluded.friendship,breeding=excluded.breeding""",
        (
            item,
            body.species,
            body.breed,
            body.sex,
            body.born,
            body.size,
            body.intact,
            body.friendship,
            body.breeding,
        ),
    )
    consent(db, user.id, f"pet:{item}:friendship", body.friendship)
    consent(db, user.id, f"pet:{item}:breeding", body.breeding)


@router.post("/pets", status_code=201)
def create_pet(body: Create, user: Current, db: Database) -> MyPet:
    item, new = new_key(db, user, "pet", body.key, body)
    if new:
        db.execute("SELECT 1 FROM account WHERE id=%s FOR UPDATE", (user.id,))
        if (
            one(
                db,
                "SELECT count(*) AS n FROM publication WHERE owner_id=%s AND kind='pet'",
                (user.id,),
            )["n"]
            >= 50
        ):
            raise HTTPException(409, "pet_limit")
        publish(
            db,
            user,
            item,
            "pet",
            title=body.name,
            body=body.notes,
            media_id=body.media_id,
            visible=body.friendship or body.breeding,
        )
        details(db, user, item, body)
    return private(get_pet(db, item, user.id))


@router.patch("/pets/{item}")
def update_pet(item: UUID, body: Update, user: Current, db: Database) -> MyPet:
    revise(
        db,
        user,
        item,
        "pet",
        body.revision,
        title=body.name,
        body=body.notes,
        media_id=body.media_id,
        visible=body.friendship or body.breeding,
    )
    db.execute(
        "UPDATE proof SET status='revoked' WHERE pet_id=%s AND status IN ('pending','verified')",
        (item,),
    )
    details(db, user, item, body)
    return private(get_pet(db, item, user.id))


@router.delete("/pets/{item}")
def delete_pet(item: UUID, user: Current, db: Database) -> Ok:
    own(db, user, item, "pet")
    db.execute("DELETE FROM publication WHERE id=%s", (item,))
    consent(db, user.id, f"pet:{item}:deleted", True)
    return Ok()
