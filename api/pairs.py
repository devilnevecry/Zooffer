import os
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import Field

from .auth import Input, User, reveal
from .db import DB, Conn, Row, require

router = APIRouter()
Goal = Literal["friend", "breed"]


def profiles(c: Conn, ids: list[UUID]) -> list[Row]:
    return c.execute(
        """select p.*,date_part('year',age(p.born))*12+date_part('month',age(p.born)) as months,
 proof.lineage,policy.min_months,policy.max_months,photo.id as photo from pets p
 left join media proof on proof.pet=p.id and proof.kind='proof' and proof.state='approved' and proof.expires>now()
 left join policies policy on policy.revision=proof.revision and policy.breed=p.breed and policy.active and policy.expires>now()
 left join media photo on photo.pet=p.id and photo.kind='photo' and photo.state='approved'
 where p.id=any(%s)""",
        (ids,),
    ).fetchall()


def reason(p: Row, goal: Goal) -> str | None:
    if not p["friendship" if goal == "friend" else "breeding"]:
        return "consent"
    if p.get("rejected"):
        return "rejected"
    if not p["reviewed"]:
        return "review"
    if goal == "breed":
        if os.getenv("BREEDING_APPROVAL") != "v1" or p["breed"].endswith("_other"):
            return "closed"
        if not p["intact"]:
            return "intact"
        if not p["lineage"] or not p["min_months"]:
            return "proof"
        if not p["min_months"] <= p["months"] <= p["max_months"]:
            return "age"
    return None


def compatible(a: Row, b: Row, goal: Goal) -> bool:
    if a["owner"] == b["owner"] or a["breed"].split("_")[0] != b["breed"].split("_")[0]:
        return False
    if reason(a, goal) or reason(b, goal):
        return False
    return goal == "friend" or (
        a["breed"] == b["breed"]
        and a["sex"] != b["sex"]
        and set(a["lineage"]).isdisjoint(b["lineage"])
    )


def public(p: Row) -> Row:
    return {k: p[k] for k in ("id", "name", "breed", "months", "sex", "photo")}


def pair(c: Conn, uid: UUID, pet: UUID, target: UUID, goal: Goal) -> tuple[Row, Row]:
    c.execute(
        "select id from pets where id in (%s,%s) order by id for update", (pet, target)
    ).fetchall()
    items = {p["id"]: p for p in profiles(c, [pet, target])}
    a, b = require(items.get(pet)), require(items.get(target))
    if (
        a["owner"] != uid
        or not compatible(a, b, goal)
        or require(
            c.execute("select blocked(%s,%s) as deny", (uid, b["owner"])).fetchone()
        )["deny"]
    ):
        raise HTTPException(404, "missing")
    return a, b


@router.get("/discovery")
def discover(c: DB, u: User, pet: UUID, goal: Goal) -> Row:
    mine = profiles(c, [pet])
    if not mine or mine[0]["owner"] != u["id"]:
        raise HTTPException(404, "missing")
    issue = reason(mine[0], goal)
    if issue:
        return {"reason": issue, "items": []}
    ids = c.execute(
        """select id from pets p where reviewed and not blocked(%s,owner) and owner<>%s
 and not exists(select from votes where src=%s and dst=p.id and goal=%s)
 and (case when %s='friend' then friendship else breeding end) order by updated desc limit 250""",
        (u["id"], u["id"], pet, goal, goal),
    ).fetchall()
    items = profiles(c, [i["id"] for i in ids])
    return {
        "items": [
            public(p)
            for p in sorted(items, key=lambda x: x["updated"], reverse=True)
            if compatible(mine[0], p, goal)
        ][:50]
    }


@router.get("/discovery/photo/{target}")
def photo(target: UUID, pet: UUID, goal: Goal, c: DB, u: User) -> Response:
    _, b = pair(c, u["id"], pet, target, goal)
    file = require(
        c.execute("select encrypted from media where id=%s", (b["photo"],)).fetchone()
    )
    return Response(reveal(file["encrypted"], "photo"), media_type="image/jpeg")


@router.post("/votes")
def vote(pet: UUID, target: UUID, goal: Goal, like: bool, c: DB, u: User) -> Row:
    _, b = pair(c, u["id"], pet, target, goal)
    c.execute(
        "insert into votes(src,dst,goal,liked) values(%s,%s,%s,%s) on conflict do nothing",
        (pet, target, goal, like),
    )
    both = require(
        c.execute(
            """select count(*) as n from votes where (src,dst) in ((%s,%s),(%s,%s)) and goal=%s and liked""",
            (pet, target, target, pet, goal),
        ).fetchone()
    )
    if both["n"] != 2:
        return {"match": None}
    lo, hi = sorted((pet, target))
    room = c.execute(
        "insert into matches(a,b,goal) values(%s,%s,%s) on conflict do nothing returning id",
        (lo, hi, goal),
    ).fetchone()
    if room:
        c.execute(
            "insert into notices(owner,subject,kind) select id,%s,'match' from accounts where id in (%s,%s) and alerts",
            (room["id"], u["id"], b["owner"]),
        )
    else:
        room = require(
            c.execute(
                "select id from matches where a=%s and b=%s and goal=%s and closed is null",
                (lo, hi, goal),
            ).fetchone()
        )
    return {"match": room["id"]}


def membership(c: Conn, uid: UUID, room: UUID) -> Row:
    row = require(
        c.execute(
            """select m.id,m.goal,p.id as pet,t.id as target from matches m
 join pets p on p.id in (a,b) join pets t on t.id in(a,b) and t.id<>p.id
 where m.id=%s and p.owner=%s and m.closed is null""",
            (room, uid),
        ).fetchone()
    )
    _, target = pair(c, uid, row["pet"], row["target"], row["goal"])
    require(
        c.execute(
            "select id from matches where id=%s and closed is null for update", (room,)
        ).fetchone()
    )
    return row | {"name": target["name"]}


@router.get("/matches")
def rooms(c: DB, u: User) -> list[Row]:
    rows = c.execute(
        """select m.id,m.goal,m.a,m.b from matches m join pets p on p.id in(m.a,m.b)
 where p.owner=%s and m.closed is null order by m.created desc limit 50""",
        (u["id"],),
    ).fetchall()
    result = []
    for r in rows:
        try:
            result.append(membership(c, u["id"], r["id"]))
        except HTTPException:
            continue
    return result


@router.delete("/matches/{room}")
def close(room: UUID, c: DB, u: User) -> None:
    info = membership(c, u["id"], room)
    c.execute("update matches set closed=now() where id=%s", (room,))
    c.execute(
        "delete from votes where goal=%s and src in (%s,%s) and dst in (%s,%s)",
        (info["goal"], info["pet"], info["target"], info["pet"], info["target"]),
    )


class Message(Input):
    nonce: UUID = Field(strict=False)
    body: str = Field(min_length=1, max_length=1500)


@router.post("/matches/{room}")
def send(room: UUID, data: Message, c: DB, u: User) -> None:
    membership(c, u["id"], room)
    c.execute(
        "insert into messages(owner,room,nonce,body) values(%s,%s,%s,%s) on conflict do nothing",
        (u["id"], room, data.nonce, data.body),
    )


@router.get("/matches/{room}")
def read(room: UUID, c: DB, u: User) -> list[Row]:
    membership(c, u["id"], room)
    return c.execute(
        "select id,body,created,owner=%s as mine from messages where room=%s order by created desc limit 50",
        (u["id"], room),
    ).fetchall()[::-1]


@router.post("/block/{target}")
def block(target: UUID, c: DB, u: User) -> None:
    other = require(
        c.execute(
            "select owner from pets where id=%s union select owner from entries where id=%s",
            (target, target),
        ).fetchone()
    )["owner"]
    uid = u["id"]
    c.execute(
        "select id from pets where owner in (%s,%s) order by id for update",
        (uid, other),
    ).fetchall()
    c.execute(
        "insert into blocks(owner,target) values(%s,%s) on conflict do nothing",
        (uid, other),
    )
    c.execute(
        "update matches set closed=now() from pets p,pets t where p.id=a and t.id=b and blocked(p.owner,t.owner) and %s in (p.owner,t.owner) and closed is null",
        (uid,),
    )
    c.execute(
        "delete from votes using pets p,pets t where p.id=src and t.id=dst and blocked(p.owner,t.owner) and %s in (p.owner,t.owner)",
        (uid,),
    )


@router.get("/blocks")
def blocks(c: DB, u: User) -> list[Row]:
    return c.execute(
        "select id,created from blocks where owner=%s order by created desc", (u["id"],)
    ).fetchall()


@router.delete("/blocks/{record}")
def unblock(record: UUID, c: DB, u: User) -> None:
    require(
        c.execute(
            "delete from blocks where owner=%s and id=%s returning id",
            (u["id"], record),
        ).fetchone()
    )
