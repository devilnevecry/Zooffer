import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from urllib.parse import parse_qsl
from uuid import UUID

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field

from .db import DB, Conn, Row, require

router = APIRouter()
mode = os.environ["MODE"]
if mode not in ("local", "test", "staging", "production"):
    raise RuntimeError("MODE")
local = mode in ("local", "test")
origin = os.environ["ORIGIN"]
if not origin.startswith(
    ("http://127.0.0.1:", "http://localhost:") if local else ("https://",)
):
    raise RuntimeError("ORIGIN")
cipher = AESGCM(bytes.fromhex(os.environ["MEDIA_KEY"]))
hasher = PasswordHasher()
Area = Literal["north", "center", "south"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


def seal(data: bytes, label: str) -> bytes:
    nonce = os.urandom(12)
    return nonce + cipher.encrypt(nonce, data, label.encode())


def reveal(data: bytes, label: str) -> bytes:
    return cipher.decrypt(data[:12], data[12:], label.encode())


def session(req: Request) -> str:
    return hashlib.sha256(req.cookies.get("sid", "").encode()).hexdigest()


def current(req: Request, c: DB) -> Row:
    row = c.execute(
        """select a.id,a.area,a.alerts,a.staff,a.consent,a.telegram is not null as linked,
 coalesce(elevated>now(),false) as elevated, until from accounts a join sessions s on s.owner=a.id
 left join access_until x on x.owner=a.id where digest=%s and expires>now()""",
        (session(req),),
    ).fetchone()
    if not row:
        raise HTTPException(401, "login")
    return row


User = Annotated[Row, Depends(current)]


def staff(u: Row, role: str = "moderator") -> None:
    if u["staff"] != role or not u["elevated"]:
        raise HTTPException(403, "mfa")


def issue(c: Conn, uid: UUID, res: Response, req: Request) -> dict[str, bool]:
    token = secrets.token_urlsafe(40)
    c.execute("delete from sessions where digest=%s or expires<=now()", (session(req),))
    c.execute(
        "insert into sessions(digest,owner,expires) values(%s,%s,now()+interval '12 hours')",
        (hashlib.sha256(token.encode()).hexdigest(), uid),
    )
    res.set_cookie(
        "sid", token, httponly=True, secure=not local, samesite="lax", max_age=43200
    )
    return {"ok": True}


class Consent(Input):
    area: Area
    adult: Literal[True]
    agree: Literal[True]


class Web(Consent):
    login: str = Field(pattern="^[a-z0-9_-]{4,40}$")
    password: str = Field(min_length=12, max_length=128)
    signup: bool


@router.post("/auth/web")
def web(data: Web, c: DB, req: Request, res: Response) -> dict[str, bool]:
    if not local:
        raise HTTPException(403, "closed")
    user: Row | None
    if data.signup:
        user = require(
            c.execute(
                "insert into accounts(login,password,area,consent) values(%s,%s,%s,'v1') returning id",
                (data.login, hasher.hash(data.password), data.area),
            ).fetchone()
        )
    else:
        user = c.execute(
            "select id,password from accounts where login=%s", (data.login,)
        ).fetchone()
        try:
            if not user or not hasher.verify(user["password"], data.password):
                raise HTTPException(401, "credentials")
        except VerifyMismatchError:
            raise HTTPException(401, "credentials")
    return issue(c, user["id"], res, req)


def validate_telegram(raw: str, c: Conn) -> int:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise HTTPException(403, "closed")
    try:
        items = parse_qsl(
            raw,
            keep_blank_values=True,
            strict_parsing=True,
            errors="strict",
            max_num_fields=24,
        )
        fields = dict(items)
        if len(fields) != len(items) or any(
            not k.isidentifier() or "\n" in v or "\r" in v for k, v in items
        ):
            raise ValueError
        sig = fields.pop("hash")
        signed = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
        key = hmac.digest(b"WebAppData", token.encode(), "sha256")
        digest = hmac.new(key, signed.encode(), "sha256").hexdigest()
        if (
            not hmac.compare_digest(digest, sig)
            or not 0 <= int(time.time()) - int(fields["auth_date"]) <= 300
        ):
            raise ValueError
        subject = json.loads(fields["user"])["id"]
        if type(subject) is not int or not 0 < subject < 2**63:
            raise ValueError
    except (KeyError, ValueError, TypeError, RecursionError):
        raise HTTPException(401, "telegram")
    if not c.execute(
        "insert into used_auth values(%s) on conflict do nothing returning digest",
        (digest,),
    ).fetchone():
        raise HTTPException(401, "replay")
    return subject


class Telegram(Consent):
    raw: str = Field(max_length=8192)


@router.post("/auth/telegram")
def telegram(data: Telegram, c: DB, req: Request, res: Response) -> dict[str, bool]:
    subject = validate_telegram(data.raw, c)
    user = c.execute("select id from accounts where telegram=%s", (subject,)).fetchone()
    if not user:
        if not local and os.getenv("REGISTRATION_APPROVAL") != "v1":
            raise HTTPException(403, "closed")
        user = require(
            c.execute(
                "insert into accounts(telegram,area,consent) values(%s,%s,'v1') returning id",
                (subject, data.area),
            ).fetchone()
        )
    return issue(c, user["id"], res, req)


class Link(Input):
    raw: str
    confirm: Literal[True]


@router.post("/auth/link")
def link(data: Link, c: DB, u: User, req: Request, res: Response) -> dict[str, bool]:
    subject = validate_telegram(data.raw, c)
    if not c.execute(
        "update accounts set telegram=%s where id=%s and telegram is null returning id",
        (subject, u["id"]),
    ).fetchone():
        raise HTTPException(409, "linked")
    return issue(c, u["id"], res, req)


@router.get("/me")
def me(u: User) -> Row:
    return u


@router.post("/logout")
def logout(c: DB, u: User, res: Response) -> None:
    c.execute("delete from sessions where owner=%s", (u["id"],))
    res.delete_cookie("sid")


class Preferences(Input):
    alerts: bool
    area: Area


@router.put("/me")
def settings(data: Preferences, c: DB, u: User) -> None:
    c.execute(
        "update accounts set alerts=%s,area=%s where id=%s",
        (data.alerts, data.area, u["id"]),
    )


class Code(Input):
    code: str = Field(pattern="^[0-9]{6}$")


@router.post("/auth/mfa")
def step(data: Code, c: DB, u: User, req: Request) -> None:
    row = require(
        c.execute(
            "select otp from accounts where id=%s and staff is not null for update",
            (u["id"],),
        ).fetchone()
    )
    step = int(time.time() / 30)
    if not row["otp"] or not pyotp.TOTP(reveal(row["otp"], "otp").decode()).verify(
        data.code, for_time=step * 30
    ):
        raise HTTPException(403, "mfa")
    if not c.execute(
        "update accounts set last_step=%s where id=%s and coalesce(last_step,0)<%s returning id",
        (step, u["id"], step),
    ).fetchone():
        raise HTTPException(403, "mfa")
    c.execute(
        "update sessions set elevated=now()+interval '5 minutes' where digest=%s",
        (session(req),),
    )
    audit(c, u, "elevate", u["id"], "TOTP")


def audit(c: Conn, u: Row, action: str, subject: UUID, reason: str) -> None:
    c.execute(
        "insert into audit(actor,action,subject,reason) values(%s,%s,%s,%s)",
        (u["id"], action, subject, reason),
    )


@router.get("/me/export")
def export(c: DB, u: User) -> dict[str, Any]:
    uid = u["id"]
    result: Row = {
        "account": c.execute(
            "select id,login,telegram,consent,area,alerts,created from accounts where id=%s",
            (uid,),
        ).fetchone()
    }
    for table in [
        "pets",
        "entries",
        "messages",
        "reports",
        "interactions",
        "blocks",
        "invoices",
        "notices",
        "tickets",
    ]:
        result[table] = c.execute(
            sql.SQL("select * from {} where owner=%s").format(sql.Identifier(table)),
            (uid,),
        ).fetchall()
    result["votes"] = c.execute(
        "select v.* from votes v join pets p on p.id=v.src where p.owner=%s", (uid,)
    ).fetchall()
    result["files"] = c.execute(
        "select m.id,m.kind,m.pet,m.state from media m join pets p on m.pet=p.id where p.owner=%s",
        (uid,),
    ).fetchall()
    result["exported"] = datetime.now(UTC)
    return result


@router.delete("/me")
def erase(c: DB, u: User, res: Response, confirm: Literal["DELETE"]) -> None:
    if u["staff"]:
        raise HTTPException(403, "staff")
    c.execute("delete from accounts where id=%s", (u["id"],))
    res.delete_cookie("sid")
