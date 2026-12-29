"""A pet introduction is a live, purpose-limited permission, never a private profile grant."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field, StrictBool

from .auth import Current, Member, consent
from .base import Input, Ok, Species
from .content import check_media, missing, safe_text
from .db import Conn, Database, Row, first, one, rows, sql
from .media import image_response
from .pets import PET_SELECT, Goal, Sex, Size, exclusion, get_pet, prepare
from .trust import block, lock_pair, notify, report

router = APIRouter()


class Candidate(BaseModel):
    id: UUID
    name: str
    species: Species
    breed: str
    age_months: int
    sex: Sex
    size: Size
    notes: str
    city: str
    photo: bool
    verified_until: datetime | None


def card(r: Row, goal: Goal) -> Candidate:
    return Candidate(
        **r,
        photo=bool(r["media_id"]),
        verified_until=r["proof_expires"] if goal == "breeding" else None,
    )


def compatible(a: Row, b: Row, goal: Goal) -> bool:
    if a["owner_id"] == b["owner_id"] or a["suspended"] or b["suspended"]:
        return False
    if (
        a["city"] != b["city"]
        or a["species"] != b["species"]
        or exclusion(a, goal)
        or exclusion(b, goal)
    ):
        return False
    return goal == "friendship" or (
        a["policy"] == b["policy"]
        and a["breed"] == b["breed"]
        and a["sex"] != b["sex"]
        and not set(a["lineage_hashes"]).intersection(b["lineage_hashes"])
    )


def authorize(db: Conn, user: Member, source: UUID, target: UUID, goal: Goal) -> tuple[Row, Row]:
    # Lock both owners and profiles in canonical order. Re-read all inputs after waiting.
    owners = first(
        db,
        """SELECT b.owner_id FROM publication a,publication b
        WHERE a.id=%s AND a.owner_id=%s AND a.kind='pet' AND b.kind='pet' AND b.id=%s""",
        (source, user.id, target),
    )
    if not owners:
        missing()
    lock_pair(db, user.id, owners["owner_id"])
    db.execute(
        "SELECT id FROM publication WHERE id IN (%s,%s) ORDER BY id FOR NO KEY UPDATE",
        (source, target),
    )
    a = get_pet(db, source, user.id)
    b = get_pet(db, target)
    if not compatible(a, b, goal):
        missing()
    return a, b


class Discovery(BaseModel):
    cards: list[Candidate]
    next_cursor: UUID | None
    exclusions: list[str]


@router.get("/discovery")
def discover(
    user: Current,
    db: Database,
    pet: UUID,
    goal: Goal,
    breed: str | None = None,
    size: Size | None = None,
    local: bool = False,
    cursor: UUID | None = None,
    limit: int = Query(20, ge=1, le=50),
) -> Discovery:
    source = get_pet(db, pet, user.id)
    exclusions = exclusion(source, goal)
    if exclusions:
        return Discovery(cards=[], next_cursor=None, exclusions=exclusions)
    data = rows(
        db,
        sql(
            PET_SELECT,
            """ WHERE a.city=%s AND p.species=%s AND u.state='published'
       AND NOT a.suspended AND u.owner_id<>%s AND NOT blocked(%s,u.owner_id)
       AND (%s::text IS NULL OR p.breed=%s) AND (%s::text IS NULL OR p.size=%s)
       AND (NOT %s OR a.district=%s)
       AND (CASE WHEN %s='breeding' THEN p.breeding ELSE p.friendship END)
       AND NOT EXISTS (SELECT 1 FROM vote v WHERE v.source=%s AND v.target=p.id AND v.goal=%s)
       AND (%s::uuid IS NULL OR p.id>%s) ORDER BY p.id LIMIT %s""",
        ),
        (
            source["city"],
            source["species"],
            user.id,
            user.id,
            breed,
            breed,
            size,
            size,
            local,
            user.district,
            goal,
            pet,
            goal,
            cursor,
            cursor,
            limit + 1,
        ),
    )
    cards = [card(r, goal) for r in data[:limit] if compatible(source, prepare(r), goal)]
    return Discovery(
        cards=cards, next_cursor=data[limit - 1]["id"] if len(data) > limit else None, exclusions=[]
    )


@router.get("/discovery/{item}/image", response_class=Response)
def candidate_image(item: UUID, pet: UUID, goal: Goal, user: Current, db: Database) -> Response:
    _, b = authorize(db, user, pet, item, goal)
    r = first(db, "SELECT sealed FROM media WHERE id=%s AND purpose='photo'", (b["media_id"],))
    if not r:
        missing()
    return image_response(r["sealed"])


class Pair(Input):
    source: UUID
    target: UUID
    goal: Goal


class Vote(Pair):
    liked: StrictBool


class Receipt(BaseModel):
    match_id: UUID | None


@router.post("/votes")
def vote(body: Vote, user: Current, db: Database) -> Receipt:
    s, t, g = body.source, body.target, body.goal
    a, b = authorize(db, user, s, t, g)
    # Like/pass is a set operation. A retry cannot replace a decision in the current scope.
    db.execute(
        """INSERT INTO vote(source,target,goal,liked) VALUES(%s,%s,%s,%s)
       ON CONFLICT DO NOTHING""",
        (s, t, g, body.liked),
    )
    if (
        one(db, "SELECT liked FROM vote WHERE source=%s AND target=%s AND goal=%s", (s, t, g))[
            "liked"
        ]
        != body.liked
    ):
        raise HTTPException(409, "conflict")
    if not body.liked or not first(
        db, "SELECT 1 FROM vote WHERE source=%s AND target=%s AND goal=%s AND liked", (t, s, g)
    ):
        return Receipt(match_id=None)
    low, high = sorted((s, t))
    result = first(
        db,
        """INSERT INTO introduction(low,high,goal) VALUES(%s,%s,%s)
        ON CONFLICT DO NOTHING RETURNING id""",
        (low, high, g),
    )
    if result:
        for owner, other in [(a, b), (b, a)]:
            notify(db, owner["owner_id"], other["owner_id"], "match", result["id"], result["id"])
    else:
        result = one(
            db,
            "SELECT id FROM introduction WHERE low=%s AND high=%s AND goal=%s AND closed_at IS NULL",
            (low, high, g),
        )
    return Receipt(match_id=result["id"])


class Flag(Pair):
    action: Literal["report", "block"]
    reason: str = Field(default="", max_length=300)


@router.post("/discovery/flag")
def safety(body: Flag, user: Current, db: Database) -> Ok:
    _, b = authorize(db, user, body.source, body.target, body.goal)
    if body.action == "block":
        block(db, user.id, b["owner_id"])
    else:
        if len(body.reason) < 3:
            raise HTTPException(422, "invalid_input")
        report(
            db, user.id, b["owner_id"], b["id"], "pet", body.reason, b["name"] + " " + b["notes"]
        )
    return Ok()


class Match(BaseModel):
    id: UUID
    goal: Goal
    source: UUID
    created_at: datetime
    pet: Candidate
    unread: int


MATCH_QUERY = """SELECT i.*,a.owner_id AS low_owner,b.owner_id AS high_owner,
     (SELECT count(*) FROM message msg WHERE msg.conversation=i.id AND msg.sender<>%s AND
       msg.created_at>COALESCE((SELECT seen FROM read_cursor WHERE conversation=i.id AND account_id=%s),'-infinity')) AS unread
     FROM introduction i JOIN publication a ON a.id=i.low JOIN publication b ON b.id=i.high
     WHERE i.closed_at IS NULL AND %s IN (a.owner_id,b.owner_id) AND NOT blocked(a.owner_id,b.owner_id) """


def participants(r: Row, user: Member) -> tuple[UUID, UUID]:
    return (r["low"], r["high"]) if r["low_owner"] == user.id else (r["high"], r["low"])


def scope(db: Conn, user: Member, item: UUID) -> tuple[Match, UUID]:
    r = first(db, MATCH_QUERY + " AND i.id=%s", (user.id, user.id, user.id, item))
    if not r:
        missing()
    s, t = participants(r, user)
    _, b = authorize(db, user, s, t, r["goal"])
    if not first(
        db,
        "SELECT 1 FROM introduction WHERE id=%s AND closed_at IS NULL FOR NO KEY UPDATE",
        (item,),
    ):
        missing()
    return Match(**r, source=s, pet=card(b, r["goal"])), b["owner_id"]


@router.get("/matches")
def matches(user: Current, db: Database, before: UUID | None = None) -> list[Match]:
    data = rows(
        db,
        sql(
            MATCH_QUERY,
            """ AND (%s::uuid IS NULL OR (i.created_at,i.id)<(SELECT created_at,id FROM introduction WHERE id=%s))
        ORDER BY i.created_at DESC,i.id DESC LIMIT 50""",
        ),
        (user.id, user.id, user.id, before, before),
    )
    if not data:
        return []
    ids = list({i[field] for i in data for field in ["low", "high"]})
    all_pets = {r["id"]: prepare(r) for r in rows(db, PET_SELECT + " WHERE p.id=ANY(%s)", (ids,))}
    result = []
    for r in data:
        s, t = participants(r, user)
        if s in all_pets and t in all_pets and compatible(all_pets[s], all_pets[t], r["goal"]):
            result.append(Match(**r, source=s, pet=card(all_pets[t], r["goal"])))
    return result


@router.post("/matches/{item}/close")
def close(item: UUID, user: Current, db: Database) -> Ok:
    current, _ = scope(db, user, item)
    db.execute("UPDATE introduction SET closed_at=now() WHERE id=%s", (item,))
    db.execute(
        "DELETE FROM vote WHERE (source,target) IN ((%s,%s),(%s,%s)) AND goal=%s",
        (current.source, current.pet.id, current.pet.id, current.source, current.goal),
    )
    return Ok()


@router.post("/matches/{item}/block")
def close_and_block(item: UUID, user: Current, db: Database) -> Ok:
    _, other = scope(db, user, item)
    block(db, user.id, other)
    return Ok()


class Text(Input):
    client_id: UUID
    body: str = Field(min_length=1, max_length=1500)


class Message(BaseModel):
    id: UUID
    mine: bool
    body: str
    created_at: datetime


@router.post("/matches/{item}/messages")
def send(item: UUID, body: Text, user: Current, db: Database) -> Message:
    _, other = scope(db, user, item)
    value = safe_text(body.body)
    r = first(
        db,
        """INSERT INTO message(conversation,sender,client_id,body) VALUES (%s,%s,%s,%s)
      ON CONFLICT DO NOTHING RETURNING *""",
        (item, user.id, body.client_id, value),
    )
    if r:
        notify(db, other, user.id, "message", item, r["id"])
    else:
        r = one(
            db, "SELECT * FROM message WHERE sender=%s AND client_id=%s", (user.id, body.client_id)
        )
        if r["conversation"] != item or r["body"] != value:
            raise HTTPException(409, "key_reused")
    return Message(**r, mine=True)


class Shared(BaseModel):
    id: UUID
    mine: bool
    expires: datetime


class Conversation(BaseModel):
    match: Match
    messages: list[Message]
    more: bool
    shares: list[Shared]


@router.get("/matches/{item}/messages")
def messages(item: UUID, user: Current, db: Database, before: UUID | None = None) -> Conversation:
    current, _ = scope(db, user, item)
    data = rows(
        db,
        """SELECT id,sender=%s AS mine,body,created_at FROM message
       WHERE conversation=%s AND (%s::uuid IS NULL OR (created_at,id)<(SELECT created_at,id
        FROM message WHERE id=%s AND conversation=%s)) ORDER BY created_at DESC,id DESC LIMIT 51""",
        (user.id, item, before, before, item),
    )
    shares = rows(
        db,
        """SELECT s.id,m.owner_id=%s AS mine,s.expires FROM document_share s JOIN media m ON m.id=s.media_id
        WHERE s.conversation=%s AND s.expires>now() ORDER BY s.created_at DESC LIMIT 50""",
        (user.id, item),
    )
    return Conversation(
        match=current,
        messages=[Message(**m) for m in reversed(data[:50])],
        more=len(data) > 50,
        shares=[Shared(**r) for r in shares],
    )


@router.post("/matches/{item}/read/{message}")
def read(item: UUID, message: UUID, user: Current, db: Database) -> Ok:
    scope(db, user, item)
    if not first(
        db,
        """INSERT INTO read_cursor(conversation,account_id,seen)
      SELECT conversation,%s,created_at FROM message WHERE id=%s AND conversation=%s
      ON CONFLICT(conversation,account_id) DO UPDATE SET seen=GREATEST(read_cursor.seen,excluded.seen)
      RETURNING seen""",
        (user.id, message, item),
    ):
        missing()
    return Ok()


class Reason(Input):
    reason: str = Field(min_length=3, max_length=300)


@router.post("/matches/{item}/report/{message}")
def report_message(item: UUID, message: UUID, body: Reason, user: Current, db: Database) -> Ok:
    _, other = scope(db, user, item)
    m = first(
        db,
        "SELECT body FROM message WHERE id=%s AND conversation=%s AND sender=%s",
        (message, item, other),
    )
    if not m:
        missing()
    report(db, user.id, other, message, "message", body.reason, m["body"])
    return Ok()


class Grant(Input):
    media_id: UUID
    consent: StrictBool


@router.post("/matches/{item}/shares")
def share(item: UUID, body: Grant, user: Current, db: Database) -> Shared:
    scope(db, user, item)
    if not body.consent:
        raise HTTPException(422, "consent")
    check_media(db, user, body.media_id, "vault")
    r = one(
        db,
        """INSERT INTO document_share(conversation,media_id,expires) VALUES(%s,%s,now()+interval '1 day')
      ON CONFLICT(conversation,media_id) DO UPDATE SET expires=CASE WHEN document_share.expires<=now() THEN excluded.expires ELSE document_share.expires END
      RETURNING id,expires""",
        (item, body.media_id),
    )
    consent(db, user.id, f"share:{r['id']}", True)
    return Shared(**r, mine=True)


@router.get("/matches/{item}/shares/{grant}", response_class=Response)
def open_share(item: UUID, grant: UUID, user: Current, db: Database) -> Response:
    scope(db, user, item)
    r = first(
        db,
        """SELECT m.sealed FROM document_share s JOIN media m ON m.id=s.media_id
      WHERE s.id=%s AND s.conversation=%s AND s.expires>now() AND m.purpose='vault'""",
        (grant, item),
    )
    if not r:
        missing()
    return image_response(r["sealed"])


@router.delete("/matches/{item}/shares/{grant}")
def revoke(item: UUID, grant: UUID, user: Current, db: Database) -> Ok:
    if not first(
        db,
        """DELETE FROM document_share s USING media m
       WHERE s.id=%s AND s.conversation=%s AND s.media_id=m.id AND m.owner_id=%s RETURNING s.id""",
        (grant, item, user.id),
    ):
        missing()
    consent(db, user.id, f"share:{grant}", False)
    return Ok()
