import os
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import Field

from .auth import Area, Input, User, reveal
from .db import DB, Conn, Row, require
from .pets import Breed

router = APIRouter()
Kind = Literal[
    "post",
    "question",
    "story",
    "comment",
    "group",
    "walk",
    "lost",
    "service",
    "shelter",
    "catalog",
    "hazard",
    "place",
]


class Entry(Input):
    kind: Kind
    body: str = Field(min_length=2, max_length=1800)
    area: Area
    parent: UUID | None = Field(default=None, strict=False)
    breed: Breed | None = None
    starts: datetime | None = Field(default=None, strict=False)
    capacity: int | None = Field(default=None, ge=1, le=100)
    photo: UUID | None = Field(default=None, strict=False)


def entry(c: Conn, uid: UUID, eid: UUID) -> Row:
    return require(
        c.execute(
            "select e.* from entries e where e.id=%s and visible(e,%s) and e.state='approved' for update",
            (eid, uid),
        ).fetchone()
    )


@router.post("/entries")
def create(data: Entry, c: DB, u: User) -> Row:
    uid = u["id"]
    now = datetime.now(UTC)
    expiry = None
    if data.kind == "catalog" and os.getenv("CATALOG_APPROVAL") != "v1":
        raise HTTPException(403, "closed")
    if data.parent:
        parent = entry(c, uid, data.parent)
        if parent["kind"] == "group" and data.kind in ("post", "question"):
            if uid != parent["owner"]:
                require(
                    c.execute(
                        "select id from interactions where entry=%s and kind='join' and owner=%s",
                        (data.parent, uid),
                    ).fetchone()
                )
        elif parent["kind"] not in ("post", "question") or data.kind != "comment":
            raise HTTPException(422, "scope")
    elif data.kind == "comment":
        raise HTTPException(422, "scope")
    if data.photo:
        require(
            c.execute(
                """select m.id from media m join pets p on p.id=m.pet where m.id=%s and p.owner=%s and m.kind='photo' and m.state='approved'""",
                (data.photo, uid),
            ).fetchone()
        )
    if data.kind == "walk":
        if (
            not data.starts
            or not data.starts.tzinfo
            or data.starts <= now
            or not data.capacity
        ):
            raise HTTPException(422, "date")
        expiry = data.starts
    elif data.kind == "lost":
        expiry = now + timedelta(days=14)
    elif data.kind == "story":
        expiry = now + timedelta(days=1)
    return require(
        c.execute(
            """insert into entries(owner,kind,body,area,parent,breed,starts,capacity,expires,photo)
 values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id,state""",
            (
                uid,
                data.kind,
                data.body,
                data.area,
                data.parent,
                data.breed,
                data.starts,
                data.capacity,
                expiry,
                data.photo,
            ),
        ).fetchone()
    )


@router.get("/entries")
def listing(
    c: DB,
    u: User,
    kind: Kind | None = None,
    parent: UUID | None = None,
    item: UUID | None = None,
    before: datetime | None = None,
    following: bool = False,
    area: Area | None = None,
) -> list[Row]:
    uid = u["id"]
    return c.execute(
        """select e.id,e.kind,e.state,e.body,e.area,e.created,e.updated,e.starts,e.capacity,e.breed,e.photo,e.parent,e.expires,
 e.owner=%(uid)s as mine,(select count(*) from interactions where entry=e.id and kind='react') as reactions,
 (select count(*) from interactions where entry=e.id and kind='join') as participants,
 array(select kind from interactions where entry=e.id and owner=%(uid)s) as actions
 from entries e where visible(e,%(uid)s) and
 (%(item)s::uuid=e.id or (%(item)s::uuid is null and e.parent is not distinct from %(parent)s::uuid))
 and (%(kind)s::text is null or kind=%(kind)s) and (%(area)s::text is null or area=%(area)s)
 and (%(before)s::timestamptz is null or e.created<%(before)s)
 and (not %(following)s or exists(select from interactions i join entries f on f.id=i.entry where i.kind='follow' and i.owner=%(uid)s and f.owner=e.owner))
 order by e.created desc,e.id desc limit 50""",
        {
            "uid": uid,
            "item": item,
            "parent": parent,
            "kind": kind,
            "area": area,
            "before": before,
            "following": following,
        },
    ).fetchall()


@router.get("/entries/{eid}/photo")
def photo(eid: UUID, c: DB, u: User) -> Response:
    e = entry(c, u["id"], eid)
    f = require(
        c.execute(
            "select encrypted from media where id=%s and kind='photo' and state='approved'",
            (e["photo"],),
        ).fetchone()
    )
    return Response(reveal(f["encrypted"], "photo"), media_type="image/jpeg")


class Text(Input):
    body: str = Field(min_length=2, max_length=1800)


@router.put("/entries/{eid}")
def edit(eid: UUID, data: Text, c: DB, u: User) -> None:
    require(
        c.execute(
            "update entries set body=%s,updated=now(),state='pending' where id=%s and owner=%s and state<>'closed' returning id",
            (data.body, eid, u["id"]),
        ).fetchone()
    )


@router.post("/entries/{eid}/close")
def finish(eid: UUID, c: DB, u: User) -> None:
    require(
        c.execute(
            "update entries set state='closed',updated=now() where id=%s and owner=%s returning id",
            (eid, u["id"]),
        ).fetchone()
    )


@router.delete("/entries/{eid}")
def delete(eid: UUID, c: DB, u: User) -> None:
    require(
        c.execute(
            "delete from entries where id=%s and owner=%s returning id", (eid, u["id"])
        ).fetchone()
    )


Action = Literal["react", "join", "request", "sighting", "follow"]


class Interaction(Text):
    slot: datetime | None = Field(default=None, strict=False)


@router.put("/entries/{eid}/{action}")
def interact(
    eid: UUID, action: Action, c: DB, u: User, data: Interaction | None = None
) -> Row:
    uid = u["id"]
    e = entry(c, uid, eid)
    types = {
        "react": ["post", "question", "comment", "story"],
        "join": ["group", "walk"],
        "request": ["service", "shelter", "catalog"],
        "sighting": ["lost"],
        "follow": ["post", "question"],
    }
    if e["kind"] not in types[action] or (uid == e["owner"] and action != "react"):
        raise HTTPException(403, "scope")
    if action in ("request", "sighting") and not data:
        raise HTTPException(422, "body")
    slot = data.slot if data else None
    if slot and (
        action != "request"
        or e["kind"] != "service"
        or not slot.tzinfo
        or slot <= datetime.now(UTC)
        or slot.second
        or slot.microsecond
    ):
        raise HTTPException(422, "date")
    prev = c.execute(
        "select id from interactions where owner=%s and entry=%s and kind=%s",
        (uid, eid, action),
    ).fetchone()
    if prev:
        return prev
    if (
        action == "join"
        and e["kind"] == "walk"
        and (
            require(
                c.execute(
                    "select count(*) as n from interactions where entry=%s and kind='join'",
                    (eid,),
                ).fetchone()
            )["n"]
            >= e["capacity"]
        )
    ):
        raise HTTPException(409, "full")
    return require(
        c.execute(
            "insert into interactions(entry,owner,kind,body,slot) values(%s,%s,%s,%s,%s) returning id",
            (eid, uid, action, data.body if data else None, slot),
        ).fetchone()
    )


@router.delete("/entries/{eid}/{action}")
def leave(eid: UUID, action: Action, c: DB, u: User) -> None:
    if action == "request":
        raise HTTPException(403, "scope")
    c.execute(
        "delete from interactions where entry=%s and owner=%s and kind=%s",
        (eid, u["id"], action),
    )


@router.get("/requests")
def requests(c: DB, u: User) -> list[Row]:
    return c.execute(
        """select i.id,i.slot,i.kind,i.entry,i.body,i.state,i.created,i.owner=%s as mine,e.body as title
 from interactions i join entries e on e.id=i.entry where %s in (i.owner,e.owner) and not blocked(i.owner,e.owner)
 and i.kind in ('request','sighting') and visible(e,%s) and e.state='approved' order by i.created desc limit 50""",
        (u["id"], u["id"], u["id"]),
    ).fetchall()


@router.post("/requests/{rid}")
def transition(
    rid: UUID,
    state: Literal["accepted", "declined", "done", "cancelled"],
    c: DB,
    u: User,
) -> None:
    require(
        c.execute(
            """update interactions i set state=%s from entries e where e.id=i.entry and i.id=%s and i.kind='request' and (%s<>'accepted' or i.slot is null or i.slot>now())
 and not blocked(i.owner,e.owner) and e.state='approved' and
 ((i.owner=%s and %s='cancelled' and i.state in ('open','accepted')) or
 (e.owner=%s and ((i.state='open' and %s in ('accepted','declined')) or (i.state='accepted' and %s='done'))))
 returning i.id""",
            (state, rid, state, u["id"], state, u["id"], state, state),
        ).fetchone()
    )


@router.get("/notices")
def notices(c: DB, u: User) -> list[Row]:
    return c.execute(
        """select id,subject,kind,created,seen from notices n where owner=%s and
 (exists(select from entries e where e.id=n.subject and e.state='approved' and visible(e,%s))
 or exists(select from matches m where m.id=n.subject and m.closed is null))
 order by created desc limit 50""",
        (u["id"], u["id"]),
    ).fetchall()


@router.post("/notices")
def seen(c: DB, u: User) -> None:
    c.execute("update notices set seen=true where owner=%s", (u["id"],))


@router.post("/reports/{subject}")
def report(subject: UUID, data: Text, c: DB, u: User) -> None:
    require(
        c.execute(
            "select id from entries e where id=%s and visible(e,%s) union select id from pets where id=%s and reviewed",
            (subject, u["id"], subject),
        ).fetchone()
    )
    c.execute(
        "insert into reports(owner,subject,reason) values(%s,%s,%s)",
        (u["id"], subject, data.body),
    )
