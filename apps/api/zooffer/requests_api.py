"""Participants can arrange a booking only through an approved listing."""

from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, Field

from .auth import Current, Member
from .base import Input, Ok
from .community import Concern, Created, raise_concern
from .config import settings
from .content import State, missing, new_key, publish, safe_text
from .db import Conn, Database, Row, first, rows, sql
from .directory import ListingKind, scoped
from .security import vault
from .trust import lock_pair, notify

router = APIRouter()
type RequestState = Literal[
    "requested", "accepted", "declined", "cancelled", "performed", "completed"
]
type Channel = Literal["app", "onsite"]


class RequestInput(Input):
    key: UUID
    channel: Channel
    slot: AwareDatetime | None = None
    body: str = Field(min_length=3, max_length=600)


class Ticket(Created):
    listing_id: UUID
    title: str
    kind: ListingKind
    state: RequestState
    incoming: bool
    eligible: bool
    channel: Channel
    slot: datetime | None
    body: str
    created_at: datetime
    updated_at: datetime
    review_state: State | None


TICKETS = """SELECT r.*,p.title,p.kind,r.provider=%s AS incoming,v.state AS review_state,
    (p.state='published' AND l.verified_until>now() AND l.revoked_at IS NULL) AS eligible
    FROM service_request r JOIN listing l ON r.listing_id=l.id JOIN publication p ON p.id=l.id
    JOIN account a ON a.id=r.provider JOIN account b ON b.id=r.requester
    LEFT JOIN service_review s ON s.request_id=r.id LEFT JOIN publication v ON v.id=s.id
    WHERE %s IN (r.requester,r.provider) AND NOT a.suspended AND NOT b.suspended
    AND NOT blocked(r.requester,r.provider) AND (p.kind<>'product' OR %s) """


def present(r: Row) -> Ticket:
    return Ticket(**r, body=vault().decrypt(r["sealed"]).decode())


def ticket(db: Conn, user: Member, item: UUID, *, lock: bool = False) -> Row:
    args = (user.id, user.id, settings().catalog, item)
    r = first(db, TICKETS + "AND r.id=%s", args)
    if not r:
        missing()
    if lock:
        lock_pair(db, r["provider"], r["requester"])
        db.execute("SELECT id FROM publication WHERE id=%s FOR UPDATE", (r["listing_id"],))
        r = first(db, TICKETS + "AND r.id=%s FOR UPDATE OF r", args)
        if not r:
            missing()
    return r


@router.post("/directory/{item}/requests", status_code=201)
def create(item: UUID, body: RequestInput, user: Current, db: Database) -> Created:
    first_read = scoped(db, user, item)
    lock_pair(db, user.id, first_read["owner_id"])
    listing = scoped(db, user, item, lock=True)
    key, new = new_key(db, user, f"request:{item}", body.key, body)
    if new:
        if not listing["available"]:
            raise HTTPException(409, "unavailable_listing")
        if listing["kind"] == "service":
            moment = datetime.now(UTC)
            slot = body.slot.astimezone(UTC) if body.slot else None
            if (
                not slot
                or not moment < slot <= min(moment + timedelta(days=90), listing["verified_until"])
                or slot.minute not in (0, 30)
                or slot.second
                or slot.microsecond
            ):
                raise HTTPException(422, "invalid_slot")
        elif body.slot or body.channel != "app":
            raise HTTPException(422, "invalid_input")
        db.execute(
            """INSERT INTO service_request(id,listing_id,requester,provider,slot,channel,sealed)
             VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            (
                key,
                item,
                user.id,
                listing["owner_id"],
                body.slot,
                body.channel,
                vault().encrypt(safe_text(body.body).encode()),
            ),
        )
        notify(db, listing["owner_id"], user.id, "request", key, key)
    return Created(id=key)


@router.get("/requests")
def inbox(user: Current, db: Database, cursor: UUID | None = None) -> list[Ticket]:
    return [
        present(r)
        for r in rows(
            db,
            sql(
                TICKETS,
                """AND (%s::uuid IS NULL OR (r.created_at,r.id)<(SELECT created_at,id FROM service_request WHERE id=%s)) ORDER BY r.created_at DESC,r.id DESC LIMIT 50""",
            ),
            (user.id, user.id, settings().catalog, cursor, cursor),
        )
    ]


@router.get("/requests/{item}")
def detail(item: UUID, user: Current, db: Database) -> Ticket:
    return present(ticket(db, user, item))


class Change(Input):
    state: Literal["accepted", "declined", "cancelled", "performed", "completed"]


@router.put("/requests/{item}")
def transition(item: UUID, body: Change, user: Current, db: Database) -> Ticket:
    r = ticket(db, user, item, lock=True)
    dest = body.state
    incoming = r["incoming"]
    if (dest in ("accepted", "declined", "performed") and not incoming) or (
        dest == "completed" and incoming
    ):
        raise HTTPException(403, "role_denied")
    state = r["state"]
    if state == dest:
        return present(r)
    allowed = {
        "requested": {"accepted", "declined", "cancelled"},
        "accepted": {"performed", "cancelled"},
        "performed": {"completed", "cancelled"},
    }
    if dest not in allowed.get(state, set()) or (
        not r["eligible"] and dest not in ("cancelled", "declined")
    ):
        raise HTTPException(409, "conflict")
    if r["slot"] is not None:
        now = datetime.now(UTC)
        if dest == "accepted":
            if r["slot"] <= now:
                raise HTTPException(409, "slot_expired")
            if first(
                db,
                "SELECT 1 FROM service_request WHERE provider=%s AND slot=%s AND state IN ('accepted','performed','completed')",
                (user.id, r["slot"]),
            ):
                raise HTTPException(409, "slot_taken")
        if dest == "performed" and r["slot"] > now:
            raise HTTPException(409, "slot_future")
    db.execute("UPDATE service_request SET state=%s,updated_at=now() WHERE id=%s", (dest, item))
    notify(db, r["requester"] if incoming else r["provider"], user.id, "request", item, uuid4())
    return present(ticket(db, user, item))


class NoteInput(Input):
    key: UUID
    body: str = Field(min_length=1, max_length=600)


class Note(Created):
    body: str
    mine: bool
    created_at: datetime


@router.post("/requests/{item}/notes", status_code=201)
def add_note(item: UUID, body: NoteInput, user: Current, db: Database) -> Created:
    r = ticket(db, user, item, lock=True)
    if not r["eligible"] or r["state"] not in ("accepted", "performed"):
        raise HTTPException(409, "conflict")
    key, new = new_key(db, user, "note:" + str(item), body.key, body)
    if new:
        db.execute(
            "INSERT INTO request_note(id,request_id,sender,sealed) VALUES(%s,%s,%s,%s)",
            (key, item, user.id, vault().encrypt(safe_text(body.body).encode())),
        )
        notify(
            db, r["requester"] if r["incoming"] else r["provider"], user.id, "request", item, key
        )
    return Created(id=key)


@router.get("/requests/{item}/notes")
def notes(item: UUID, user: Current, db: Database, before: UUID | None = None) -> list[Note]:
    ticket(db, user, item)
    result = rows(
        db,
        """SELECT id,sender=%s AS mine,created_at,sealed FROM request_note WHERE request_id=%s
       AND (%s::uuid IS NULL OR (created_at,id)<(SELECT created_at,id FROM request_note WHERE request_id=%s AND id=%s)) ORDER BY created_at DESC,id DESC LIMIT 50""",
        (user.id, item, before, item, before),
    )
    return [Note(**r, body=vault().decrypt(r["sealed"]).decode()) for r in reversed(result)]


@router.post("/requests/{item}/flag")
def flag_request(
    item: UUID, body: Concern, user: Current, db: Database, note: UUID | None = None
) -> Ok:
    r = ticket(db, user, item)
    peer = r["requester"] if r["incoming"] else r["provider"]
    if note:
        msg = first(
            db,
            "SELECT sealed FROM request_note WHERE request_id=%s AND id=%s AND sender=%s",
            (item, note, peer),
        )
        if not msg:
            missing()
        text = vault().decrypt(msg["sealed"]).decode()
    else:
        text = vault().decrypt(r["sealed"]).decode() if r["incoming"] else ""
    raise_concern(
        db,
        user,
        {"id": item, "owner_id": peer, "kind": "request", "title": r["title"], "body": text},
        body,
    )
    return Ok()


class Feedback(Input):
    key: UUID
    body: str = Field(min_length=5, max_length=600)


class Review(Created):
    body: str
    created_at: datetime
    mine: bool


@router.post("/requests/{item}/review", status_code=201)
def review(item: UUID, body: Feedback, user: Current, db: Database) -> Created:
    r = ticket(db, user, item, lock=True)
    if r["incoming"] or r["kind"] != "service" or r["state"] != "completed" or not r["eligible"]:
        raise HTTPException(403, "role_denied")
    key, new = new_key(db, user, "feedback:" + str(item), body.key, body)
    if new:
        publish(db, user, key, "review", title=r["title"], body=body.body)
        db.execute("INSERT INTO service_review(id,request_id) VALUES(%s,%s)", (key, item))
    return Created(id=key)


@router.get("/directory/{item}/reviews")
def reviews(item: UUID, user: Current, db: Database, cursor: UUID | None = None) -> list[Review]:
    scoped(db, user, item)
    return [
        Review(**r)
        for r in rows(
            db,
            """SELECT p.id,p.body,p.created_at,p.owner_id=%s AS mine
      FROM service_review v JOIN publication p ON v.id=p.id JOIN service_request r ON r.id=v.request_id
      JOIN account a ON a.id=p.owner_id WHERE r.listing_id=%s AND p.state='published'
      AND r.state='completed' AND NOT blocked(p.owner_id,%s) AND NOT a.suspended AND (%s::uuid IS NULL OR p.id>%s)
      ORDER BY p.id LIMIT 50""",
            (user.id, item, user.id, cursor, cursor),
        )
    ]


@router.post("/directory/{item}/reviews/{entry}/flag")
def flag_review(item: UUID, entry: UUID, body: Concern, user: Current, db: Database) -> Ok:
    scoped(db, user, item)
    r = first(
        db,
        """SELECT p.* FROM publication p JOIN service_review v ON p.id=v.id JOIN service_request s ON s.id=v.request_id
       WHERE s.listing_id=%s AND p.id=%s AND p.state='published' AND NOT blocked(p.owner_id,%s)""",
        (item, entry, user.id),
    )
    if not r:
        missing()
    raise_concern(db, user, r, body)
    return Ok()
