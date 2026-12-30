"""District-only notices, sightings and walks. No user coordinate fields."""

from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, Field, StrictBool

from .auth import Current, Member, consent
from .base import Input, Ok, Species
from .community import Concern, Created, Toggle, raise_concern
from .content import State, missing, new_key, own, publish, revise, safe_text
from .db import Conn, Database, Row, first, rows, sql
from .media import image_response
from .security import vault
from .trust import notify, report

router = APIRouter()
type LocalKind = Literal["lost", "walk", "place", "hazard"]
type LostKind = Literal["missing", "found"]


class LocalInput(Input):
    key: UUID
    title: str = Field(min_length=2, max_length=90)
    body: str = Field(min_length=3, max_length=900)
    district: str = Field(min_length=1, max_length=50)


class WalkInput(LocalInput):
    starts: AwareDatetime
    capacity: int = Field(ge=2, le=40)
    public_place: StrictBool


class LostInput(LocalInput):
    species: Species
    lost_kind: LostKind
    starts: AwareDatetime
    media_id: UUID | None = None
    alerts: StrictBool
    shared: StrictBool


class PlaceInput(LocalInput):
    kind: Literal["place", "hazard"]


class LocalCard(BaseModel):
    id: UUID
    revision: int
    kind: LocalKind
    title: str
    body: str
    mine: bool
    state: State
    district: str
    starts: datetime
    ends: datetime
    species: Species | None
    lost_kind: LostKind | None
    capacity: int | None
    participants: int
    going: bool
    photo: bool
    shared: bool
    closed_at: datetime | None
    outcome: str | None


def area(db: Conn, city: str, district: str) -> None:
    if not first(db, "SELECT id FROM district WHERE id=%s AND city=%s", (district, city)):
        raise HTTPException(422, "district")


def location(
    db: Conn, user: Member, body: LocalInput, kind: LocalKind, starts: datetime, ends: datetime
) -> UUID:
    item, new = new_key(db, user, kind, body.key, body)
    if new:
        area(db, user.city, body.district)
        lost = body if isinstance(body, LostInput) else None
        publish(
            db,
            user,
            item,
            kind,
            title=body.title,
            body=body.body,
            media_id=lost.media_id if lost else None,
        )
        db.execute(
            """INSERT INTO local_item(id,district,starts,ends,capacity,species,lost_kind,alerts,shared)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                item,
                body.district,
                starts,
                ends,
                body.capacity if isinstance(body, WalkInput) else None,
                lost.species if lost else None,
                lost.lost_kind if lost else None,
                lost.alerts if lost else False,
                lost.shared if lost else False,
            ),
        )
        if lost:
            consent(db, user.id, f"lost:{item}:link", lost.shared)
            consent(db, user.id, f"lost:{item}:broadcast", lost.alerts)
        if kind == "walk":
            db.execute("INSERT INTO rsvp(walk_id,account_id) VALUES(%s,%s)", (item, user.id))
    return item


@router.post("/walks", status_code=201)
def walk(body: WalkInput, user: Current, db: Database) -> Created:
    now = datetime.now(UTC)
    if not body.public_place or not now < body.starts <= now + timedelta(days=90):
        raise HTTPException(422, "meeting")
    return Created(
        id=location(db, user, body, "walk", body.starts, body.starts + timedelta(hours=3))
    )


@router.post("/lost", status_code=201)
def lost(body: LostInput, user: Current, db: Database) -> Created:
    now = datetime.now(UTC)
    if not now - timedelta(days=365) <= body.starts <= now + timedelta(minutes=1):
        raise HTTPException(422, "lost_time")
    db.execute("SELECT id FROM account WHERE id=%s FOR NO KEY UPDATE", (user.id,))
    duplicate = first(
        db,
        """SELECT 1 FROM publication p JOIN local_item l ON l.id=p.id LEFT JOIN request_key k ON k.result=p.id
        WHERE p.owner_id=%s AND p.title=%s AND p.kind='lost' AND l.lost_kind=%s AND l.ends>now()
        AND p.state IN ('pending','published') AND k.key IS DISTINCT FROM %s""",
        (user.id, body.title, body.lost_kind, body.key),
    )
    if duplicate:
        raise HTTPException(409, "duplicate_notice")
    return Created(id=location(db, user, body, "lost", body.starts, now + timedelta(hours=72)))


@router.post("/places", status_code=201)
def place(body: PlaceInput, user: Current, db: Database) -> Created:
    now = datetime.now(UTC)
    return Created(
        id=location(
            db,
            user,
            body,
            body.kind,
            now,
            now + timedelta(days=2 if body.kind == "hazard" else 365),
        )
    )


SELECT_LOCAL = """SELECT l.*,p.title,p.body,p.revision,p.owner_id,p.owner_id=%s AS mine,p.kind,
    CASE WHEN l.ends<=now() THEN 'closed' ELSE p.state END AS state,p.media_id IS NOT NULL AS photo,
    (SELECT count(*) FROM rsvp v WHERE v.walk_id=l.id) AS participants,
    EXISTS(SELECT 1 FROM rsvp v WHERE v.walk_id=l.id AND v.account_id=%s) AS going
    FROM local_item l JOIN publication p ON p.id=l.id JOIN account a ON a.id=p.owner_id
    WHERE a.city=%s AND NOT a.suspended AND NOT blocked(p.owner_id,%s)
    AND (p.owner_id=%s OR (p.state='published' AND l.ends>now() AND l.closed_at IS NULL)) """


def scope(db: Conn, user: Member, item: UUID) -> Row:
    row = first(
        db, SELECT_LOCAL + " AND l.id=%s", (user.id, user.id, user.city, user.id, user.id, item)
    )
    if not row:
        missing()
    return row


@router.get("/local")
def local_list(
    user: Current,
    db: Database,
    kind: LocalKind | None = None,
    district: str | None = None,
    cursor: UUID | None = None,
    mine: bool = False,
) -> list[LocalCard]:
    result = rows(
        db,
        sql(
            SELECT_LOCAL,
            """AND (%s::text IS NULL OR p.kind=%s)
         AND (%s::text IS NULL OR l.district=%s)
         AND ((%s AND p.owner_id=%s) OR (NOT %s AND l.ends>now() AND p.state<>'closed'))
         AND (%s::uuid IS NULL OR (p.created_at,p.id)<(SELECT created_at,id FROM publication WHERE id=%s))
         ORDER BY p.created_at DESC,p.id DESC LIMIT 50""",
        ),
        (
            user.id,
            user.id,
            user.city,
            user.id,
            user.id,
            kind,
            kind,
            district,
            district,
            mine,
            user.id,
            mine,
            cursor,
            cursor,
        ),
    )
    return [LocalCard(**r) for r in result]


@router.get("/local/{item}")
def detail(item: UUID, user: Current, db: Database) -> LocalCard:
    return LocalCard(**scope(db, user, item))


@router.get("/local/{item}/image", response_class=Response)
def local_image(item: UUID, user: Current, db: Database) -> Response:
    scope(db, user, item)
    r = first(
        db,
        "SELECT m.sealed FROM publication p JOIN media m ON m.id=p.media_id WHERE p.id=%s AND m.purpose='photo'",
        (item,),
    )
    if not r:
        missing()
    return image_response(r["sealed"])


@router.post("/local/{item}/flag")
def flag(item: UUID, body: Concern, user: Current, db: Database) -> Ok:
    raise_concern(db, user, scope(db, user, item), body)
    return Ok()


@router.put("/walks/{item}/rsvp")
def rsvp(item: UUID, body: Toggle, user: Current, db: Database) -> LocalCard:
    # Count seats in a fresh statement after the walk lock, so concurrent commits are visible.
    db.execute("SELECT id FROM local_item WHERE id=%s FOR UPDATE", (item,))
    card = scope(db, user, item)
    if (
        card["kind"] != "walk"
        or card["state"] != "published"
        or card["mine"]
        or card["starts"] <= datetime.now(UTC)
    ):
        raise HTTPException(409, "conflict")
    if body.enabled and not card["going"]:
        if card["participants"] >= card["capacity"]:
            raise HTTPException(409, "full")
        db.execute("INSERT INTO rsvp(walk_id,account_id) VALUES (%s,%s)", (item, user.id))
        notify(db, card["owner_id"], user.id, "walk", item, item)
    elif not body.enabled:
        db.execute("DELETE FROM rsvp WHERE walk_id=%s AND account_id=%s", (item, user.id))
    return LocalCard(**scope(db, user, item))


class UpdateSearch(Input):
    body: str = Field(min_length=3, max_length=900)
    revision: int = Field(gt=0)
    shared: StrictBool


@router.patch("/lost/{item}")
def update_search(item: UUID, body: UpdateSearch, user: Current, db: Database) -> Ok:
    db.execute("SELECT id FROM local_item WHERE id=%s FOR UPDATE", (item,))
    original = own(db, user, item, "lost", body.revision)
    row = scope(db, user, item)
    if row["state"] == "closed":
        raise HTTPException(409, "conflict")
    if original["body"] != body.body:
        revise(
            db,
            user,
            item,
            "lost",
            body.revision,
            title=original["title"],
            body=body.body,
            media_id=original["media_id"],
        )
        # A revision must not reset the search clock or replay broadcasts.
        db.execute("UPDATE local_item SET alerts=false WHERE id=%s", (item,))
        db.execute("DELETE FROM notice WHERE target=%s AND kind='lost'", (item,))
        consent(db, user.id, f"lost:{item}:broadcast", False)
    else:
        db.execute(
            "UPDATE publication SET updated_at=now(),revision=revision+1 WHERE id=%s", (item,)
        )
    if body.shared != row["shared"]:
        db.execute("UPDATE local_item SET shared=%s WHERE id=%s", (body.shared, item))
        consent(db, user.id, f"lost:{item}:link", body.shared)
    return Ok()


class Close(Input):
    home: StrictBool = False


@router.post("/local/{item}/close")
def close(item: UUID, body: Close, user: Current, db: Database) -> Ok:
    db.execute("SELECT id FROM local_item WHERE id=%s FOR UPDATE", (item,))
    row = scope(db, user, item)
    own(db, user, item, row["kind"])
    if row["closed_at"]:
        return Ok()
    kind = row["kind"]
    outcome = (
        "home" if body.home and kind == "lost" else "cancelled" if kind == "walk" else "closed"
    )
    db.execute(
        "UPDATE local_item SET closed_at=now(),outcome=%s,shared=false,alerts=false WHERE id=%s",
        (outcome, item),
    )
    db.execute("UPDATE publication SET state='closed',updated_at=now() WHERE id=%s", (item,))
    db.execute("DELETE FROM notice WHERE target=%s", (item,))
    if kind == "walk":
        for recipient in rows(db, "SELECT account_id FROM rsvp WHERE walk_id=%s", (item,)):
            notify(db, recipient["account_id"], user.id, "walk_cancelled", item, item)
    if kind == "lost":
        consent(db, user.id, f"lost:{item}:link", False)
        consent(db, user.id, f"lost:{item}:broadcast", False)
        db.execute("DELETE FROM sighting WHERE report_id=%s", (item,))
    return Ok()


class Observation(Input):
    key: UUID
    body: str = Field(min_length=3, max_length=500)
    district: str = Field(max_length=50)
    seen_at: AwareDatetime


class Sighting(Created):
    body: str
    district: str
    seen_at: datetime


@router.post("/lost/{item}/sightings", status_code=201)
def saw(item: UUID, body: Observation, user: Current, db: Database) -> Created:
    db.execute("SELECT id FROM local_item WHERE id=%s FOR UPDATE", (item,))
    row = scope(db, user, item)
    if (
        row["kind"] != "lost"
        or row["mine"]
        or not row["starts"] <= body.seen_at <= datetime.now(UTC) + timedelta(minutes=1)
    ):
        raise HTTPException(422, "invalid_input")
    area(db, user.city, body.district)
    key, new = new_key(db, user, "sighting:" + str(item), body.key, body)
    if new:
        db.execute(
            "INSERT INTO sighting(id,report_id,witness,district,seen_at,sealed) VALUES(%s,%s,%s,%s,%s,%s)",
            (
                key,
                item,
                user.id,
                body.district,
                body.seen_at,
                vault().encrypt(safe_text(body.body).encode()),
            ),
        )
        notify(db, row["owner_id"], user.id, "sighting", item, key)
    return Created(id=key)


@router.get("/lost/{item}/sightings")
def sightings(item: UUID, user: Current, db: Database) -> list[Sighting]:
    row = scope(db, user, item)
    if row["kind"] != "lost" or not row["mine"] or row["state"] != "published":
        missing()
    return [
        Sighting(**r, body=vault().decrypt(r["sealed"]).decode())
        for r in rows(
            db,
            """SELECT id,seen_at,sealed,district FROM sighting WHERE report_id=%s AND NOT blocked(witness,%s)
           ORDER BY created_at DESC LIMIT 50""",
            (item, user.id),
        )
    ]


@router.post("/lost/{item}/sightings/{entry}/flag")
def flag_sighting(item: UUID, entry: UUID, body: Concern, user: Current, db: Database) -> Ok:
    own(db, user, item, "lost")
    r = first(db, "SELECT witness,sealed FROM sighting WHERE report_id=%s AND id=%s", (item, entry))
    if not r:
        missing()
    if body.action == "report" and len(body.reason) >= 3:
        report(
            db,
            user.id,
            r["witness"],
            entry,
            "sighting",
            body.reason,
            vault().decrypt(r["sealed"]).decode(),
        )
    elif body.action == "block":
        from .trust import block

        block(db, user.id, r["witness"])
    else:
        raise HTTPException(422, "invalid_input")
    return Ok()


def public_report(db: Conn, item: UUID) -> Row | None:
    return first(
        db,
        """SELECT p.id,p.title,p.body,l.species,l.lost_kind,l.starts,l.ends,
      d.ru,d.en,p.media_id IS NOT NULL AS photo
      FROM local_item l JOIN district d ON d.id=l.district JOIN publication p ON l.id=p.id
      JOIN account a ON a.id=p.owner_id WHERE l.id=%s AND p.state='published' AND p.kind='lost'
      AND NOT a.suspended AND l.shared AND l.closed_at IS NULL AND l.ends>now()""",
        (item,),
    )
