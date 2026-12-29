"""Authentication, consent receipts and revocable same-origin sessions."""

import hashlib
import hmac
import json
import re
import secrets
import smtplib
import ssl
import time
from datetime import datetime
from email.message import EmailMessage
from typing import Annotated, Literal
from urllib.parse import parse_qsl
from uuid import UUID, uuid4

import pyotp
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StrictBool

from .base import Input, Locale, Ok
from .config import settings
from .db import Conn, Database, first, one, rows
from .http import problem
from .security import consume, digest, session_digest, vault

router = APIRouter()
type Role = Literal["owner", "moderator", "reviewer", "admin", "support"]
type Provider = Literal["email", "telegram"]
MAX_SESSION = 7 * 86400


class Member(BaseModel):
    id: UUID
    city: str
    district: str
    locale: Locale
    role: Role
    nearby_alerts: bool
    notifications: bool
    step_up: bool
    fresh: bool
    providers: list[Provider]
    created_at: datetime


class Session(BaseModel):
    user: Member | None
    csrf: str


def lookup(db: Conn, key: str) -> Member | None:
    r = first(
        db,
        """SELECT a.id,a.city,a.district,a.locale,a.role,a.nearby_alerts,a.notifications,a.created_at,
        COALESCE(s.mfa_at>now()-interval '10 min',false) AS step_up,
        s.authenticated_at>now()-interval '15 min' AS fresh,
        ARRAY(SELECT provider FROM identity i WHERE i.account_id=a.id ORDER BY provider) AS providers
        FROM web_session s JOIN account a ON a.id=s.account_id
        WHERE s.digest=%s AND s.expires>now() AND NOT a.suspended""",
        (key,),
    )
    return Member(**r) if r else None


def authenticated(request: Request, db: Database) -> Member:
    user = lookup(db, session_digest(request))
    if not user:
        raise HTTPException(401, "login_required")
    if request.method not in ("GET", "HEAD"):
        consume(db, f"account:{user.id}", 90, 60)
    return user


Current = Annotated[Member, Depends(authenticated)]


def require_staff(user: Member, *roles: Role) -> None:
    if user.role == "owner" or user.role not in roles:
        raise HTTPException(403, "role_denied")
    if not user.step_up:
        raise HTTPException(403, "mfa_required")


def recent(user: Member) -> None:
    if not user.fresh:
        raise HTTPException(403, "reauthenticate")
    if user.role != "owner":
        require_staff(user, user.role)


def audit(db: Conn, actor: Member, action: str, target: UUID | str, reason: str) -> None:
    db.execute(
        "INSERT INTO staff_audit(actor,actor_role,action,target,reason) VALUES(%s,%s,%s,%s,%s)",
        (actor.id, actor.role, action, str(target), reason),
    )


def consent(db: Conn, owner: UUID, purpose: str, granted: bool) -> None:
    db.execute(
        "INSERT INTO consent(account_id,purpose,version,granted) VALUES(%s,%s,%s,%s)",
        (owner, purpose, settings().policy_version, granted),
    )


def issue(
    db: Conn, request: Request, response: Response, owner: UUID, refresh: bool = False
) -> Session:
    previous = first(
        db,
        "DELETE FROM web_session WHERE digest=%s RETURNING authenticated_at",
        (session_digest(request),),
    )
    token = secrets.token_urlsafe(40)
    key = hashlib.sha256(token.encode()).hexdigest()
    db.execute(
        """INSERT INTO web_session(digest,account_id,expires,authenticated_at)
        VALUES (%s,%s,now()+%s*interval '1 second',COALESCE(%s,now()))""",
        (key, owner, MAX_SESSION, previous["authenticated_at"] if refresh and previous else None),
    )
    user = lookup(db, key)
    if not user:
        raise HTTPException(403, "account_unavailable")
    cfg = settings()
    response.set_cookie(
        cfg.cookie,
        token,
        httponly=True,
        secure=cfg.external,
        samesite="lax",
        max_age=MAX_SESSION,
        path="/",
    )
    return Session(user=user, csrf=digest("csrf", key))


@router.get("/session")
def current_session(request: Request, db: Database) -> Session:
    key = session_digest(request)
    return Session(user=lookup(db, key), csrf=digest("csrf", key))


@router.post("/session/refresh")
def refresh(request: Request, response: Response, db: Database, user: Current) -> Session:
    if not first(
        db, "SELECT 1 FROM web_session WHERE digest=%s FOR UPDATE", (session_digest(request),)
    ):
        raise HTTPException(401, "login_required")
    return issue(db, request, response, user.id, True)


def clear_cookie(response: Response) -> None:
    cfg = settings()
    response.delete_cookie(cfg.cookie, path="/", secure=cfg.external, httponly=True, samesite="lax")


@router.post("/logout")
def logout(request: Request, response: Response, db: Database, everywhere: bool = False) -> Ok:
    key = session_digest(request)
    if everywhere:
        db.execute(
            "DELETE FROM web_session WHERE account_id=(SELECT account_id FROM web_session WHERE digest=%s AND expires>now())",
            (key,),
        )
    else:
        db.execute("DELETE FROM web_session WHERE digest=%s", (key,))
    clear_cookie(response)
    return Ok()


class Registration(Input):
    city: str = Field(min_length=1, max_length=50)
    district: str = Field(min_length=1, max_length=50)
    locale: Locale
    adult: StrictBool
    terms: StrictBool
    policy: str = Field(max_length=80)


class Login(Input):
    registration: Registration | None = None
    link: StrictBool = False


def identify(
    db: Conn, request: Request, response: Response, provider: Provider, subject: str, body: Login
) -> Session:
    cfg = settings()
    subject_hash = digest(provider, subject)
    signed_in = lookup(db, session_digest(request))
    identity = first(
        db,
        "SELECT account_id FROM identity WHERE provider=%s AND subject_hash=%s FOR UPDATE",
        (provider, subject_hash),
    )
    if body.link:
        if not signed_in or body.registration is not None:
            raise HTTPException(403, "link_denied")
        recent(signed_in)
        if identity or provider in signed_in.providers:
            raise HTTPException(409, "link_conflict")
        owner = signed_in.id
        consent(db, owner, "link:" + provider, True)
    elif identity:
        if signed_in and signed_in.id != identity["account_id"]:
            raise HTTPException(409, "switch_account")
        return issue(db, request, response, identity["account_id"])
    else:
        if signed_in:
            raise HTTPException(409, "switch_account")
        if not cfg.registration:
            raise HTTPException(403, "registration_closed")
        reg = body.registration
        if not reg or not reg.adult or not reg.terms or reg.policy != cfg.policy_version:
            raise HTTPException(422, "consent_required")
        if not first(
            db,
            """SELECT 1 FROM district d JOIN city c ON d.city=c.id
            WHERE d.id=%s AND c.id=%s AND (c.enabled OR %s)""",
            (reg.district, reg.city, not cfg.external),
        ):
            raise HTTPException(422, "district")
        owner = one(
            db,
            "INSERT INTO account(city,district,locale,adult_at) VALUES(%s,%s,%s,now()) RETURNING id",
            (reg.city, reg.district, reg.locale),
        )["id"]
        for purpose in ("adult", "terms"):
            consent(db, owner, purpose, True)
    db.execute(
        "INSERT INTO identity(account_id,provider,subject_hash,sealed) VALUES(%s,%s,%s,%s)",
        (owner, provider, subject_hash, vault().encrypt(subject.encode())),
    )
    return issue(db, request, response, owner)


def telegram_user(raw: str) -> tuple[str, str]:
    """Verify exactly the launch string. Key replay protection by signed digest, not URL encoding."""
    bot = settings().bot_token
    if not bot:
        raise HTTPException(403, "telegram_disabled")
    try:
        if re.search(r"%(?![0-9a-fA-F]{2})", raw):
            raise ValueError
        pairs = parse_qsl(
            raw, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=32
        )
        data = dict(pairs)
        if len(pairs) != len(data) or any(
            not re.fullmatch(r"[a-zA-Z_0-9]+", k) or "\n" in v or "\r" in v for k, v in pairs
        ):
            raise ValueError
        signed = data.pop("hash")
        if not re.fullmatch(r"[a-f0-9]{64}", signed):
            raise ValueError
        check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
        secret = hmac.digest(b"WebAppData", bot.get_secret_value().encode(), "sha256")
        if not hmac.compare_digest(signed, hmac.digest(secret, check.encode(), "sha256").hex()):
            raise ValueError
        issued = int(data["auth_date"])
        if not -15 <= time.time() - issued <= 300:
            raise ValueError
        value = json.loads(data["user"])["id"]
        if type(value) is not int or not 0 < value < 2**53:
            raise ValueError
        return str(value), signed
    except (ValueError, TypeError, KeyError, RecursionError):
        raise HTTPException(401, "invalid_telegram") from None


class TelegramLogin(Login):
    init_data: str = Field(min_length=1, max_length=8192)


@router.post("/auth/telegram")
def telegram(body: TelegramLogin, request: Request, response: Response, db: Database) -> Session:
    subject, signature = telegram_user(body.init_data)
    if not first(
        db,
        "INSERT INTO telegram_replay VALUES(%s,now()+interval '6 min') ON CONFLICT DO NOTHING RETURNING digest",
        (signature,),
    ):
        raise HTTPException(401, "replayed")
    return identify(db, request, response, "telegram", subject, body)


def normalize_email(address: str) -> str:
    try:
        valid = validate_email(
            address,
            allow_smtputf8=False,
            check_deliverability=False,
            test_environment=not settings().external,
        )
    except EmailNotValidError:
        raise HTTPException(422, "email_invalid") from None
    if not settings().external and not valid.domain.endswith(".test"):
        raise HTTPException(422, "reserved_email")
    return valid.normalized.lower()


def deliver(address: str, challenge: UUID, code: str) -> None:
    cfg = settings()
    if not cfg.external and cfg.mailbox:
        cfg.mailbox.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = cfg.mailbox / f"{challenge}.txt"
        path.touch(mode=0o600, exist_ok=False)
        path.write_text(code)
        return
    if cfg.external and cfg.smtp_host and cfg.mail_from and cfg.smtp_user and cfg.smtp_password:
        msg = EmailMessage()
        msg["To"] = address
        msg["From"] = cfg.mail_from
        msg["Subject"] = "Zooffer · Код входа / Sign-in code"
        msg.set_content(
            f"{code}\nДействует 10 минут. Никому не сообщайте код.\nValid for 10 minutes. Never share this code."
        )
        try:
            with smtplib.SMTP_SSL(
                cfg.smtp_host, 465, timeout=5, context=ssl.create_default_context()
            ) as smtp:
                smtp.login(cfg.smtp_user, cfg.smtp_password.get_secret_value())
                smtp.send_message(msg)
                return
        except OSError:
            raise HTTPException(503, "delivery_failed") from None
    raise HTTPException(403, "email_disabled")


class EmailStart(Input):
    email: str = Field(max_length=254)
    link: StrictBool = False


class Challenge(BaseModel):
    challenge: UUID


@router.post("/auth/web/start")
def start_email(body: EmailStart, request: Request, db: Database) -> Challenge:
    address = normalize_email(body.email)
    key = session_digest(request)
    if body.link:
        user = lookup(db, key)
        if not user:
            raise HTTPException(401, "login_required")
        recent(user)
    consume(db, f"mail:{address}", 4, 600)
    challenge = uuid4()
    code = f"{secrets.randbelow(100000000):08d}"
    db.execute(
        """INSERT INTO email_challenge(id,subject_hash,digest,expires,purpose,session_digest)
       VALUES(%s,%s,%s,now()+interval '10 min',%s,%s)""",
        (
            challenge,
            digest("email", address),
            digest(str(challenge), code),
            "link" if body.link else "login",
            key if body.link else None,
        ),
    )
    deliver(address, challenge, code)
    return Challenge(challenge=challenge)


class WebLogin(Login):
    challenge: UUID
    email: str = Field(max_length=254)
    code: str = Field(pattern="^[0-9]{8}$")


@router.post("/auth/web", response_model=Session)
def email_login(
    body: WebLogin, request: Request, response: Response, db: Database
) -> Session | Response:
    address = normalize_email(body.email)
    challenge = first(
        db,
        """UPDATE email_challenge SET attempts=attempts+1
        WHERE id=%s AND expires>now() AND attempts<5 RETURNING *""",
        (body.challenge,),
    )
    if (
        not challenge
        or challenge["purpose"] != ("link" if body.link else "login")
        or (body.link and challenge["session_digest"] != session_digest(request))
        or not hmac.compare_digest(challenge["subject_hash"], digest("email", address))
        or not hmac.compare_digest(challenge["digest"], digest(str(body.challenge), body.code))
    ):
        # Return a response so the failed attempt is committed.
        return problem("invalid_code", 401)
    db.execute("DELETE FROM email_challenge WHERE id=%s", (body.challenge,))
    return identify(db, request, response, "email", address, body)


class Otp(Input):
    code: str = Field(pattern="^[0-9]{6}$")


@router.post("/staff/mfa", response_model=Session)
def step_up(body: Otp, request: Request, user: Current, db: Database) -> Session | Response:
    if user.role == "owner":
        raise HTTPException(403, "role_denied")
    consume(db, "mfa:" + str(user.id), 5, 300)
    row = one(db, "SELECT mfa,last_otp FROM account WHERE id=%s FOR UPDATE", (user.id,))
    if not row["mfa"]:
        raise HTTPException(403, "mfa_not_enrolled")
    totp = pyotp.TOTP(vault().decrypt(row["mfa"]).decode())
    counter = int(time.time()) // totp.interval
    # Accept the previous interval for clock skew, never an already used counter.
    matched = [
        step
        for step in (counter, counter - 1)
        if hmac.compare_digest(totp.generate_otp(step), body.code)
    ]
    if not matched or matched[0] <= row["last_otp"]:
        audit(db, user, "mfa.denied", user.id, "invalid")
        return problem("invalid_code", 403)
    db.execute("UPDATE account SET last_otp=%s WHERE id=%s", (matched[0], user.id))
    db.execute("UPDATE web_session SET mfa_at=now() WHERE digest=%s", (session_digest(request),))
    audit(db, user, "mfa.accepted", user.id, "step_up")
    return current_session(request, db)


class AuditItem(BaseModel):
    id: UUID
    actor: UUID | None
    actor_role: str
    action: str
    target: str
    reason: str
    created_at: datetime


@router.get("/staff/audit")
def history(user: Current, db: Database) -> list[AuditItem]:
    require_staff(user, "admin")
    return [
        AuditItem(**r)
        for r in rows(db, "SELECT * FROM staff_audit ORDER BY created_at DESC,id DESC LIMIT 50")
    ]
