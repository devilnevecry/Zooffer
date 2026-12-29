"""Versioned introduction restrictions. No diagnosis or default veterinary thresholds."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, Field

from .auth import Current, audit, consent, require_staff
from .base import Input, Ok
from .config import settings
from .content import check_media, missing, own, safe_text
from .db import Database, first, one, rows
from .media import image_response
from .pets import MyPet, get_pet, private
from .security import digest

router = APIRouter()
type CheckName = Annotated[str, Field(min_length=2, max_length=80)]


class Rule(Input):
    version: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,40}$")
    breed: str = Field(max_length=60)
    min_months: int = Field(gt=0)
    max_months: int = Field(gt=0)
    required_checks: list[CheckName] = Field(min_length=1, max_length=24)
    approval: str = Field(min_length=4, max_length=160)
    expires: AwareDatetime


class Policy(Rule):
    id: UUID
    revoked_at: datetime | None


@router.get("/staff/rules")
def policies(user: Current, db: Database) -> list[Policy]:
    require_staff(user, "admin", "reviewer")
    return [
        Policy(**{k: r[k] for k in Policy.model_fields})
        for r in rows(db, "SELECT * FROM welfare_policy ORDER BY approved_at DESC LIMIT 50")
    ]


@router.post("/staff/rules")
def policy(body: Rule, user: Current, db: Database) -> Ok:
    require_staff(user, "admin")
    cfg = settings()
    if cfg.external:
        # External deployment pins the exact expert-reviewed JSON, not an arbitrary approval string.
        import hashlib

        if (
            not cfg.breeding
            or cfg.welfare_approval != hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        ):
            raise HTTPException(403, "operator_required")
    if (
        body.breed.startswith("mixed-")
        or body.min_months > body.max_months
        or body.expires <= datetime.now(UTC)
        or len(set(body.required_checks)) != len(body.required_checks)
    ):
        raise HTTPException(422, "invalid_rule")
    if not first(db, "SELECT id FROM breed WHERE id=%s FOR UPDATE", (body.breed,)):
        missing()
    db.execute(
        "UPDATE welfare_policy SET revoked_at=now() WHERE breed=%s AND revoked_at IS NULL",
        (body.breed,),
    )
    rule = one(
        db,
        """INSERT INTO welfare_policy(breed,version,min_months,max_months,required_checks,approval,expires)
       VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (
            body.breed,
            body.version,
            body.min_months,
            body.max_months,
            body.required_checks,
            body.approval,
            body.expires,
        ),
    )
    audit(db, user, "policy.create", rule["id"], body.approval)
    return Ok()


@router.delete("/staff/rules/{item}")
def revoke_policy(item: UUID, user: Current, db: Database) -> Ok:
    require_staff(user, "admin")
    if not first(
        db,
        "UPDATE welfare_policy SET revoked_at=now() WHERE id=%s AND revoked_at IS NULL RETURNING id",
        (item,),
    ):
        missing()
    audit(db, user, "policy.revoke", item, "withdrawn")
    return Ok()


class Evidence(Input):
    media_id: UUID
    policy: UUID
    revision: int
    consent: bool


@router.post("/pets/{item}/proofs")
def submit(item: UUID, body: Evidence, user: Current, db: Database) -> MyPet:
    own(db, user, item, "pet", body.revision)
    pet = get_pet(db, item, user.id)
    if not (
        settings().breeding and pet["breeding"] and body.consent and pet["policy"] == body.policy
    ):
        raise HTTPException(403, "proof_unavailable")
    check_media(db, user, body.media_id, "proof")
    db.execute(
        "UPDATE proof SET status='revoked' WHERE pet_id=%s AND status IN ('pending','verified')",
        (item,),
    )
    db.execute(
        "INSERT INTO proof(pet_id,media_id,policy_id,revision) VALUES(%s,%s,%s,%s)",
        (item, body.media_id, body.policy, body.revision),
    )
    consent(db, user.id, f"proof:{item}:{body.policy}", True)
    return private(get_pet(db, item, user.id))


@router.delete("/pets/{item}/proofs")
def withdraw(item: UUID, user: Current, db: Database) -> Ok:
    own(db, user, item, "pet")
    db.execute("UPDATE proof SET status='revoked' WHERE pet_id=%s", (item,))
    consent(db, user.id, f"proof:{item}", False)
    return Ok()


class ProofCard(BaseModel):
    id: UUID
    name: str
    breed: str
    sex: str
    born: datetime | str
    version: str
    required_checks: list[str]
    created_at: datetime


QUEUE = """ FROM proof e JOIN publication u ON u.id=e.pet_id JOIN pet p ON p.id=u.id
 JOIN welfare_policy w ON e.policy_id=w.id JOIN media m ON m.id=e.media_id
 WHERE e.status='pending' AND u.revision=e.revision AND w.revoked_at IS NULL AND w.expires>now()
 AND u.owner_id<>%s AND m.purpose='proof' """


@router.get("/staff/proofs")
def pending(user: Current, db: Database) -> list[ProofCard]:
    require_staff(user, "reviewer")
    return [
        ProofCard(**r)
        for r in rows(
            db,
            """SELECT e.id,u.title AS name,p.breed,p.sex,p.born::text AS born,
        w.version,w.required_checks,e.created_at"""
            + QUEUE
            + " ORDER BY e.created_at,e.id LIMIT 50",
            (user.id,),
        )
    ]


@router.get("/staff/proofs/{item}/image", response_class=Response)
def image(item: UUID, user: Current, db: Database) -> Response:
    require_staff(user, "reviewer")
    row = first(db, "SELECT m.sealed" + QUEUE + " AND e.id=%s", (user.id, item))
    if not row:
        missing()
    audit(db, user, "proof.read", item, "pending_evidence")
    return image_response(row["sealed"])


class ProofDecision(Input):
    approved: bool
    checks: list[CheckName] = Field(default_factory=list, max_length=24)
    lineage_ids: list[Annotated[str, Field(pattern=r"^[a-zA-Z0-9-]{2,72}$")]] = Field(
        default_factory=list, max_length=100
    )
    reason: str = Field(min_length=3, max_length=240)
    expires: AwareDatetime | None = None


@router.post("/staff/proofs/{item}/decide")
def verify(item: UUID, body: ProofDecision, user: Current, db: Database) -> Ok:
    require_staff(user, "reviewer")
    proof = first(
        db,
        "SELECT w.required_checks,w.expires AS deadline" + QUEUE + " AND e.id=%s FOR UPDATE OF u,e",
        (user.id, item),
    )
    if not proof:
        missing()
    if body.approved and (
        not body.expires
        or not datetime.now(UTC) < body.expires <= proof["deadline"]
        or not body.lineage_ids
        or set(body.checks) != set(proof["required_checks"])
    ):
        raise HTTPException(422, "incomplete_proof")
    status = "verified" if body.approved else "rejected"
    db.execute(
        """UPDATE proof SET status=%s,checks=%s,lineage_hashes=%s,reviewed_at=now(),expires=%s,
       reason=%s WHERE id=%s""",
        (
            status,
            body.checks,
            [digest("lineage", ref.upper()) for ref in body.lineage_ids],
            body.expires,
            safe_text(body.reason),
            item,
        ),
    )
    audit(db, user, "proof." + status, item, "evidence_decision")
    return Ok()
