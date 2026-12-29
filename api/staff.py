from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field

from .auth import Input, User, audit, staff
from .db import DB, Row, require

router = APIRouter()


@router.get("/staff")
def queue(c: DB, u: User) -> list[Row]:
    staff(u)
    return c.execute(
        """select id,'pet' as category,name||' · '||breed as title,updated as created from pets where not reviewed and not rejected and owner<>%(uid)s
 union all select id,'entry',kind||' · '||body,updated from entries where state='pending' and owner<>%(uid)s
 union all select m.id,'media',m.kind||' · '||p.name,m.created from media m join pets p on m.pet=p.id where m.kind<>'vault' and m.state='pending' and p.owner<>%(uid)s
 union all select id,'report',reason||' · '||subject::text,created from reports where resolved is null and owner<>%(uid)s
 order by created limit 50""",
        {"uid": u["id"]},
    ).fetchall()


class Review(Input):
    approve: bool
    reason: str = Field(min_length=3, max_length=500)
    revision: str | None = None
    expires: datetime | None = Field(default=None, strict=False)
    lineage: list[str] | None = None


@router.post("/staff/{category}/{subject}")
def review(
    category: Literal["entry", "pet", "media", "report"],
    subject: UUID,
    data: Review,
    c: DB,
    u: User,
) -> None:
    staff(u)
    uid = u["id"]
    state = "approved" if data.approve else "rejected"
    if category == "entry":
        e = require(
            c.execute(
                "update entries set state=%s,updated=now() where id=%s and owner<>%s and state='pending' returning *",
                (state, subject, uid),
            ).fetchone()
        )
        if data.approve and e["kind"] == "lost":
            c.execute(
                """insert into notices(owner,subject,kind) select id,%s,'lost' from accounts where alerts and area=%s and id<>%s and not blocked(id,%s)""",
                (subject, e["area"], e["owner"], e["owner"]),
            )
        if data.approve and e["kind"] == "comment":
            c.execute(
                """insert into notices(owner,subject,kind) select a.id,%s,'comment' from entries p join accounts a on p.owner=a.id where p.id=%s and a.alerts and a.id<>%s""",
                (subject, e["parent"], e["owner"]),
            )
    elif category == "pet":
        require(
            c.execute(
                """update pets set reviewed=%s,rejected=not %s,friendship=friendship and %s,breeding=breeding and %s where id=%s and not reviewed and not rejected and owner<>%s returning id""",
                (data.approve, data.approve, data.approve, data.approve, subject, uid),
            ).fetchone()
        )
    elif category == "report":
        r = require(
            c.execute(
                "update reports set resolved=now() where id=%s and owner<>%s and resolved is null returning subject",
                (subject, uid),
            ).fetchone()
        )
        if data.approve:
            c.execute(
                "update entries set state='rejected',updated=now() where id=%s",
                (r["subject"],),
            )
            c.execute(
                "update pets set reviewed=false,rejected=true,breeding=false,friendship=false where id=%s",
                (r["subject"],),
            )
    else:
        m = require(
            c.execute(
                """select m.kind,p.breed from media m join pets p on p.id=m.pet where m.id=%s and p.owner<>%s and m.kind<>'vault' and m.state='pending' for update""",
                (subject, uid),
            ).fetchone()
        )
        if m["kind"] == "proof" and data.approve:
            if (
                not data.expires
                or not data.expires.tzinfo
                or not data.lineage
                or not all(x.strip() for x in data.lineage)
            ):
                raise HTTPException(422, "proof")
            require(
                c.execute(
                    "select revision from policies where revision=%s and breed=%s and active and expires>now() and %s>now()",
                    (data.revision, m["breed"], data.expires),
                ).fetchone()
            )
            c.execute(
                "update media set revision=%s,lineage=%s,expires=%s where id=%s",
                (
                    data.revision,
                    [x.strip().casefold() for x in data.lineage],
                    data.expires,
                    subject,
                ),
            )
        c.execute("update media set state=%s where id=%s", (state, subject))
    audit(c, u, category + "." + state, subject, data.reason)
