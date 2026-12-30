"""Participant-level blocking, private alerts and narrowly scoped reports."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .auth import Current, audit, require_staff
from .base import Input, Ok
from .content import missing, safe_text
from .db import Conn, Database, first, one, rows

router = APIRouter()


def lock_pair(db: Conn, a: UUID, b: UUID) -> None:
    if (
        a == b
        or len(
            rows(
                db,
                "SELECT id FROM account WHERE id IN (%s,%s) AND NOT suspended ORDER BY id FOR NO KEY UPDATE",
                (a, b),
            )
        )
        != 2
    ):
        missing()
    if one(db, "SELECT blocked(%s,%s) AS denied", (a, b))["denied"]:
        missing()


def notify(db: Conn, receiver: UUID, sender: UUID, kind: str, target: UUID, event: UUID) -> None:
    if receiver != sender:
        db.execute(
            """INSERT INTO notice(account_id,sender,kind,target,event)
            SELECT id,%s,%s,%s,%s FROM account WHERE id=%s AND notifications AND NOT suspended AND NOT blocked(id,%s)
            ON CONFLICT DO NOTHING""",
            (sender, kind, target, event, receiver, sender),
        )


def block(db: Conn, owner: UUID, target: UUID) -> None:
    lock_pair(db, owner, target)
    db.execute(
        "INSERT INTO block(owner_id,target_id) VALUES(%s,%s) ON CONFLICT DO NOTHING",
        (owner, target),
    )
    db.execute(
        """DELETE FROM vote v USING publication a,publication b WHERE
        a.id=v.source AND b.id=v.target AND (a.owner_id,b.owner_id) IN ((%s,%s),(%s,%s))""",
        (owner, target, target, owner),
    )
    db.execute(
        """UPDATE introduction i SET closed_at=now() FROM publication a,publication b
        WHERE a.id=i.low AND b.id=i.high AND i.closed_at IS NULL
        AND (a.owner_id,b.owner_id) IN ((%s,%s),(%s,%s))""",
        (owner, target, target, owner),
    )
    db.execute(
        "DELETE FROM notice WHERE (account_id,sender) IN ((%s,%s),(%s,%s))",
        (owner, target, target, owner),
    )


def report(
    db: Conn, reporter: UUID, subject: UUID, target: UUID, kind: str, reason: str, excerpt: str
) -> None:
    if reporter == subject:
        missing()
    db.execute(
        """INSERT INTO report(reporter,subject,target,kind,reason,excerpt)
        VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (reporter, subject, target, kind, safe_text(reason), excerpt[:1500]),
    )


class Blocked(BaseModel):
    id: UUID
    created_at: datetime


@router.get("/blocks")
def blocked(user: Current, db: Database) -> list[Blocked]:
    return [
        Blocked(**r)
        for r in rows(
            db,
            "SELECT id,created_at FROM block WHERE owner_id=%s ORDER BY created_at DESC LIMIT 50",
            (user.id,),
        )
    ]


@router.delete("/blocks/{item}")
def unblock(item: UUID, user: Current, db: Database) -> Ok:
    if not first(db, "DELETE FROM block WHERE id=%s AND owner_id=%s RETURNING id", (item, user.id)):
        missing()
    return Ok()


class Notice(Blocked):
    kind: str
    target: UUID
    seen_at: datetime | None


@router.get("/notifications")
def notifications(user: Current, db: Database) -> list[Notice]:
    return [
        Notice(**r)
        for r in rows(
            db,
            """SELECT * FROM notice WHERE account_id=%s AND NOT blocked(account_id,sender)
        ORDER BY created_at DESC,id DESC LIMIT 50""",
            (user.id,),
        )
    ]


@router.post("/notifications/read")
def seen(user: Current, db: Database) -> Ok:
    db.execute(
        "UPDATE notice SET seen_at=now() WHERE account_id=%s AND seen_at IS NULL", (user.id,)
    )
    return Ok()


class Case(Blocked):
    kind: str
    reason: str
    excerpt: str


@router.get("/staff/reports")
def reports(user: Current, db: Database) -> list[Case]:
    require_staff(user, "moderator")
    return [
        Case(**r)
        for r in rows(
            db,
            """SELECT * FROM report WHERE resolved_at IS NULL
        AND reporter<>%s AND subject IS DISTINCT FROM %s ORDER BY created_at,id LIMIT 50""",
            (user.id, user.id),
        )
    ]


class Resolution(Input):
    outcome: Literal["dismiss", "hide", "suspend"]
    decision: str = Field(min_length=3, max_length=240)


@router.post("/staff/reports/{item}/resolve")
def resolve(item: UUID, body: Resolution, user: Current, db: Database) -> Ok:
    require_staff(user, "moderator")
    r = first(
        db,
        "SELECT * FROM report WHERE id=%s AND reporter<>%s AND subject IS DISTINCT FROM %s FOR UPDATE",
        (item, user.id, user.id),
    )
    if not r:
        missing()
    if r["resolved_at"]:
        if r["outcome"] == body.outcome and r["decision"] == body.decision:
            return Ok()
        raise HTTPException(409, "conflict")
    reason = safe_text(body.decision)
    if body.outcome == "suspend":
        if not first(
            db,
            "UPDATE account SET suspended=true WHERE id=%s AND role='owner' RETURNING id",
            (r["subject"],),
        ):
            raise HTTPException(409, "conflict")
        db.execute("DELETE FROM web_session WHERE account_id=%s", (r["subject"],))
    elif body.outcome == "hide":
        if r["kind"] == "request":
            db.execute(
                "UPDATE service_request SET state='cancelled',updated_at=now() WHERE id=%s AND state NOT IN ('cancelled','completed','declined')",
                (r["target"],),
            )
        elif r["kind"] == "sighting":
            db.execute(
                "DELETE FROM sighting WHERE id=%s AND witness=%s", (r["target"], r["subject"])
            )
        elif r["kind"] == "message":
            db.execute(
                "UPDATE introduction SET closed_at=now() WHERE id=(SELECT conversation FROM message WHERE id=%s)",
                (r["target"],),
            )
        else:
            db.execute(
                "UPDATE publication SET state='closed',reason=%s WHERE id=%s AND owner_id=%s",
                (reason, r["target"], r["subject"]),
            )
    db.execute(
        "UPDATE report SET resolved_at=now(),outcome=%s,decision=%s WHERE id=%s",
        (body.outcome, reason, item),
    )
    audit(db, user, "case." + body.outcome, item, reason)
    return Ok()
