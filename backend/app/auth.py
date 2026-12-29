import base64, hashlib, hmac, json, os, secrets, time, struct
from datetime import datetime, timezone, timedelta
from urllib.parse import parse_qsl
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, select, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column, Session
from .db import Base, get_db

router = APIRouter(prefix="/api")
hasher = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=2)
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(32))
bearer = HTTPBearer(auto_error=False)


def utcnow():
    return datetime.now(timezone.utc)


def as_utc(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str | None] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    city: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(16), default="user")
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    legal_version: Mapped[str] = mapped_column(String(32), default="2026-12-v2")
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_mfa_step: Mapped[int] = mapped_column(BigInteger, default=-1)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    mfa_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TelegramReplay(Base):
    __tablename__ = "telegram_replays"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginAttempt(Base):
    __tablename__ = "auth_attempts"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int] = mapped_column(default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def public_user(u):
    return {"id": u.id, "name": u.name, "city": u.city, "role": u.role}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    if (
        not credentials
        or credentials.scheme.lower() != "bearer"
        or len(credentials.credentials) > 200
    ):
        raise HTTPException(401, "Authentication required")
    s = db.get(AuthSession, digest(credentials.credentials))
    if not s or as_utc(s.expires_at) < utcnow():
        raise HTTPException(401, "Session expired")
    u = db.get(User, s.user_id)
    if not u or u.disabled:
        raise HTTPException(401, "Account unavailable")
    return u


def require_admin(
    user: User = Depends(current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
):
    if user.role != "admin":
        raise HTTPException(403, "Administrator required")
    session = db.get(AuthSession, digest(credentials.credentials))
    if not session or not session.mfa_until or as_utc(session.mfa_until) <= utcnow():
        raise HTTPException(403, "Staff MFA required")
    return user


def rate_limit(db, request, action):
    # Explicit proxy trust must be configured at runtime; client.host comes from server.
    key = digest(action + ":" + (request.client.host if request.client else "unknown"))
    now = utcnow()
    if db.bind.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    db.execute(
        insert(LoginAttempt)
        .values(key=key, count=0, expires_at=now + timedelta(minutes=15))
        .on_conflict_do_nothing(index_elements=["key"])
    )
    obj = db.scalar(
        select(LoginAttempt).where(LoginAttempt.key == key).with_for_update()
    )
    if as_utc(obj.expires_at) <= now:
        obj.count = 0
        obj.expires_at = now + timedelta(minutes=15)
    obj.count += 1
    allowed = obj.count <= 20
    db.commit()
    if not allowed:
        raise HTTPException(429, "Too many attempts; retry in 15 minutes")


def issue(db, u):
    token = secrets.token_urlsafe(48)
    db.execute(delete(AuthSession).where(AuthSession.expires_at < utcnow()))
    db.add(
        AuthSession(
            digest=digest(token), user_id=u.id, expires_at=utcnow() + timedelta(days=7)
        )
    )
    db.commit()
    return {"token": token, "user": public_user(u)}


class Consent(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    adult: bool
    terms: bool
    privacy: bool
    city: str = Field(min_length=1, max_length=100)
    legal_version: str = "2026-12-v2"

    def check(self):
        if self.legal_version != "2026-12-v2" or (
            os.getenv("APP_ENV", "production") == "production"
            and "legal_version" not in self.model_fields_set
        ):
            raise HTTPException(422, "Current legal version required")
        if not all([self.adult, self.terms, self.privacy]):
            raise HTTPException(422, "Adult, terms and privacy consent required")


class Register(Consent):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    name: str = Field(min_length=2, max_length=80)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Telegram(Consent):
    init_data: str = Field(min_length=1, max_length=8192)


def live_flag(name):
    return (
        os.getenv("APP_ENV", "production") != "production"
        or os.getenv(name, "false").lower() == "true"
    )


@router.get("/auth/config")
def auth_config():
    return {
        "email_enabled": os.getenv("APP_ENV", "production") != "production",
        "telegram_enabled": bool(os.getenv("TELEGRAM_BOT_TOKEN")),
        "signups_enabled": live_flag("PUBLIC_SIGNUPS_ENABLED"),
        "matching_enabled": live_flag("BREEDING_MATCH_ENABLED"),
        "legal_version": "2026-12-v2",
    }


@router.post("/auth/register", status_code=201)
def register(data: Register, request: Request, db: Session = Depends(get_db)):
    if os.getenv("APP_ENV", "production") == "production":
        raise HTTPException(
            503, "Use Telegram sign-in; email ownership verification is not available"
        )
    rate_limit(db, request, "register")
    data.check()
    u = User(
        email=str(data.email).lower(),
        password_hash=hasher.hash(data.password),
        name=data.name,
        city=data.city,
    )
    db.add(u)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unable to register this email")
    return issue(db, u)


@router.post("/auth/login")
def login(data: Login, request: Request, db: Session = Depends(get_db)):
    if os.getenv("APP_ENV", "production") == "production":
        raise HTTPException(
            503, "Use Telegram sign-in; email ownership verification is not available"
        )
    rate_limit(db, request, "login")
    u = db.scalar(select(User).where(User.email == str(data.email).lower()))
    try:
        valid = hasher.verify(
            u.password_hash if u and u.password_hash else DUMMY_HASH, data.password
        )
    except VerificationError:
        valid = False
    if not valid or not u or not u.password_hash or u.disabled:
        raise HTTPException(401, "Invalid credentials")
    return issue(db, u)


def verified_telegram(raw):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise HTTPException(503, "Telegram authentication unavailable")
    try:
        pairs = parse_qsl(raw, strict_parsing=True, max_num_fields=32)
        fields = dict(pairs)
        if len(pairs) != len(fields):
            raise ValueError()
        supplied = fields.pop("hash")
        signed = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
        secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, signed.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(supplied, expected):
            raise ValueError()
        if abs(time.time() - int(fields["auth_date"])) > 300:
            raise ValueError()
        user = json.loads(fields["user"])
        if type(user["id"]) is not int or not 0 < user["id"] < 2**63:
            raise ValueError()
        return user
    except (ValueError, KeyError, TypeError):
        raise HTTPException(401, "Invalid Telegram data")


@router.post("/auth/telegram")
def telegram(data: Telegram, request: Request, db: Session = Depends(get_db)):
    rate_limit(db, request, "telegram")
    data.check()
    tg = verified_telegram(data.init_data)
    # Canonical signed hash, independent of query ordering or percent-encoding.
    replay = digest(dict(parse_qsl(data.init_data))["hash"])
    db.execute(delete(TelegramReplay).where(TelegramReplay.expires_at < utcnow()))
    db.add(TelegramReplay(digest=replay, expires_at=utcnow() + timedelta(minutes=11)))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Telegram data already consumed")
    if db.bind.dialect.name == "postgresql":
        from sqlalchemy import text

        db.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": tg["id"]})
    u = db.scalar(select(User).where(User.telegram_id == tg["id"]))
    if not u:
        if not live_flag("PUBLIC_SIGNUPS_ENABLED"):
            raise HTTPException(503, "Public registration is not open yet")
        u = User(
            telegram_id=tg["id"],
            name=str(tg.get("first_name", "Владелец"))[:80] or "Владелец",
            city=data.city,
        )
        db.add(u)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            u = db.scalar(select(User).where(User.telegram_id == tg["id"]))
    if not u or u.disabled:
        raise HTTPException(401, "Account unavailable")
    return issue(db, u)


@router.get("/me")
def me(u: User = Depends(current_user)):
    return public_user(u)


@router.post("/auth/logout", status_code=204)
def logout(
    c: HTTPAuthorizationCredentials = Depends(bearer),
    u: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    db.execute(delete(AuthSession).where(AuthSession.digest == digest(c.credentials)))
    db.commit()


class MFAInput(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


def totp(secret, step):
    key = base64.b32decode(secret.upper() + "=" * ((-len(secret)) % 8), casefold=True)
    raw = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    off = raw[-1] & 15
    return str(
        (int.from_bytes(raw[off : off + 4], "big") & 0x7FFFFFFF) % 1000000
    ).zfill(6)


@router.post("/auth/mfa")
def verify_mfa(
    data: MFAInput,
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    u: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if u.role != "admin":
        raise HTTPException(403, "Administrator required")
    rate_limit(db, request, "mfa")
    u = db.scalar(
        select(User)
        .where(User.id == u.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    try:
        secret = json.loads(os.getenv("ADMIN_TOTP_SECRETS", "{}")).get(str(u.id))
        if not secret or len(secret) < 32:
            raise ValueError()
        now = int(time.time()) // 30
        step = next(
            (
                x
                for x in (now, now - 1, now + 1)
                if x > u.last_mfa_step
                and hmac.compare_digest(totp(secret, x), data.code)
            ),
            None,
        )
    except (ValueError, AttributeError, TypeError):
        step = None
    if step is None:
        raise HTTPException(403, "Invalid or unavailable MFA")
    u.last_mfa_step = step
    session = db.get(AuthSession, digest(credentials.credentials))
    session.mfa_until = utcnow() + timedelta(minutes=15)
    db.commit()
    return {"verified": True, "expires_at": session.mfa_until}
