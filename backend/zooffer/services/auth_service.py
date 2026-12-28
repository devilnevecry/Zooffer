from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pyotp
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from zooffer.config import settings
from zooffer.core.enums import AuthProvider, UserRole, UserStatus
from zooffer.core.errors import ConflictError, ForbiddenError, UnauthorizedError, ValidationAppError
from zooffer.core.passwords import is_breached_password
from zooffer.core.security import (
    TelegramAuthError,
    csrf_token_for,
    generate_token,
    hash_email,
    hash_link_token,
    hash_password,
    hash_session_token,
    verify_password,
    verify_telegram_init_data,
    verify_telegram_login,
)
from zooffer.core.utils import normalize_email, utcnow
from zooffer.db.models import (
    AccountLinkToken,
    AuthIdentity,
    AuthToken,
    City,
    Consent,
    Credential,
    MfaFactor,
    Profile,
    User,
    UserPrivateData,
    UserSession,
)
from zooffer.schemas.auth import UserSelfView
from zooffer.services.email import get_email_sender

TERMS_VERSION = "2026-10-22"
PRIVACY_VERSION = "2026-10-22"
CONSENT_VERSION = "2026-10-22"
STAFF_ROLES = {UserRole.MODERATOR, UserRole.ADMIN, UserRole.SUPERADMIN}
REQUIRED_CONSENTS = {
    ("terms", TERMS_VERSION),
    ("privacy", PRIVACY_VERSION),
    ("adult", CONSENT_VERSION),
}


async def has_required_consents(db: AsyncSession, user_id: UUID) -> bool:
    rows = await db.execute(
        select(Consent.document, Consent.version).where(Consent.user_id == user_id)
    )
    return REQUIRED_CONSENTS.issubset(set(rows.all()))


async def is_onboarded(db: AsyncSession, user: User) -> bool:
    return user.onboarding_completed_at is not None and await has_required_consents(db, user.id)


async def _record_required_consents(
    db: AsyncSession, user_id: UUID, *, channel: str, ip_hash: str | None = None
) -> None:
    # Unique user/document/version means concurrent submissions are idempotent.
    stmt = pg_insert(Consent).values(
        [
            {
                "id": uuid4(),
                "user_id": user_id,
                "document": document,
                "version": version,
                "channel": channel,
                "ip_hash": ip_hash,
            }
            for document, version in sorted(REQUIRED_CONSENTS)
        ]
    )
    await db.execute(
        stmt.on_conflict_do_nothing(
            index_elements=[Consent.user_id, Consent.document, Consent.version]
        )
    )


async def _lock_active_user(db: AsyncSession, user_id: UUID) -> User:
    user = await db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None or user.status != UserStatus.ACTIVE:
        raise ForbiddenError("Аккаунт недоступен", code="account_inactive")
    return user


async def _validate_city(db: AsyncSession, city_id: int | None) -> None:
    if city_id is not None and await db.get(City, city_id) is None:
        raise ValidationAppError("Выберите существующий город", code="invalid_city")


@dataclass(slots=True)
class SessionBundle:
    user: User
    token: str
    csrf_token: str
    session: UserSession


@dataclass(slots=True)
class AuthContext:
    user: User
    session: UserSession
    token: str


class DummyHash:
    """Constant-ish work factor for login with unknown emails to reduce timing leakage."""

    _hash: str | None = None

    @classmethod
    def get(cls) -> str:
        if cls._hash is None:
            cls._hash = hash_password(generate_token(24))
        return cls._hash


async def _ensure_email_available(db: AsyncSession, email: str) -> None:
    exists = await db.scalar(
        select(UserPrivateData.user_id).where(UserPrivateData.email_hash == hash_email(email))
    )
    if exists:
        raise ConflictError(
            "Не удалось создать аккаунт. Войдите или восстановите пароль.",
            code="registration_unavailable",
        )


async def create_user_with_password(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    first_name: str,
    last_name: str | None,
    city_id: int | None,
    accepted_terms: bool,
    accepted_privacy: bool,
    confirm_adult: bool,
    marketing_opt_in: bool,
    channel: str = "web",
    ip_hash: str | None = None,
) -> User:
    if not accepted_terms or not accepted_privacy or not confirm_adult:
        raise ValidationAppError(
            "Примите условия, политику конфиденциальности и подтвердите возраст 18+"
        )
    await _validate_city(db, city_id)
    if await is_breached_password(password):
        raise ValidationAppError(
            "Этот пароль встречался в утечках. Выберите другой пароль.", code="weak_password"
        )
    email = normalize_email(email)
    await _ensure_email_available(db, email)

    user = User(
        public_id=uuid4(),
        status=UserStatus.ACTIVE,
        role=UserRole.USER,
        onboarding_completed_at=utcnow(),
    )
    db.add(user)
    await db.flush()
    db.add(
        Profile(
            user_id=user.id,
            public_first_name=first_name,
            public_last_name=last_name,
            city_id=city_id,
        )
    )
    db.add(
        UserPrivateData(
            user_id=user.id,
            email_encrypted=email,
            email_hash=hash_email(email),
        )
    )
    db.add(Credential(user_id=user.id, password_hash=hash_password(password)))
    await _record_required_consents(db, user.id, channel=channel, ip_hash=ip_hash)
    if marketing_opt_in:
        db.add(
            Consent(
                user_id=user.id,
                document="marketing",
                version=CONSENT_VERSION,
                channel=channel,
                ip_hash=ip_hash,
            )
        )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "Не удалось создать аккаунт. Войдите или восстановите пароль.",
            code="registration_unavailable",
        ) from exc
    await db.refresh(user)
    return user


async def find_user_by_email(db: AsyncSession, email: str) -> User | None:
    row = await db.execute(
        select(User)
        .join(UserPrivateData, UserPrivateData.user_id == User.id)
        .where(UserPrivateData.email_hash == hash_email(email))
    )
    return row.scalar_one_or_none()


async def authenticate_password(
    db: AsyncSession, *, email: str, password: str, mfa_code: str | None = None
) -> User:
    user = await find_user_by_email(db, email)
    if user is None:
        verify_password(password, DummyHash.get())
        raise UnauthorizedError("Неверная почта или пароль", code="invalid_credentials")
    credential = await db.get(Credential, user.id)
    if credential is None or not verify_password(password, credential.password_hash):
        raise UnauthorizedError("Неверная почта или пароль", code="invalid_credentials")
    if user.status != UserStatus.ACTIVE:
        raise ForbiddenError("Аккаунт недоступен. Обратитесь в поддержку.", code="account_inactive")
    if user.mfa_enabled:
        if not mfa_code:
            raise UnauthorizedError("Введите код двухфакторной аутентификации", code="mfa_required")
        if not await verify_totp(db, user.id, mfa_code):
            raise UnauthorizedError("Неверный код подтверждения", code="invalid_mfa")
    return user


def _matching_totp_counter(secret: str, code: str, *, now: datetime | None = None) -> int | None:
    """Return the *actual* matched counter, including the accepted clock-skew window."""
    code = code.strip()
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        return None
    totp = pyotp.TOTP(secret)
    counter = int((now or datetime.now(UTC)).timestamp()) // totp.interval
    matched = [
        candidate
        for candidate in (counter - 1, counter, counter + 1)
        if candidate >= 0 and hmac.compare_digest(totp.generate_otp(candidate), code)
    ]
    return max(matched) if matched else None


async def verify_totp(db: AsyncSession, user_id: UUID, code: str, *, commit: bool = True) -> bool:
    # Lock user first, then factor: same lock order as enrollment/disable/deletion.
    await _lock_active_user(db, user_id)
    factor = await db.scalar(
        select(MfaFactor)
        .where(
            MfaFactor.user_id == user_id,
            MfaFactor.factor_type == "totp",
            MfaFactor.confirmed_at.is_not(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if factor is None:
        return False
    matched = _matching_totp_counter(factor.secret_encrypted, code)
    if matched is None or (
        factor.last_used_counter is not None and matched <= factor.last_used_counter
    ):
        return False
    factor.last_used_counter = matched
    if commit:
        await db.commit()
    return True


async def setup_totp(db: AsyncSession, user: User) -> tuple[str, str]:
    """Create (or replace an unconfirmed) TOTP factor and return its provisioning URI."""
    user = await _lock_active_user(db, user.id)
    confirmed = await db.scalar(
        select(MfaFactor).where(MfaFactor.user_id == user.id, MfaFactor.confirmed_at.is_not(None))
    )
    if confirmed is not None:
        raise ConflictError("Двухфакторная аутентификация уже включена", code="mfa_already_enabled")
    factor = await db.scalar(
        select(MfaFactor)
        .where(MfaFactor.user_id == user.id, MfaFactor.factor_type == "totp")
        .with_for_update()
    )
    secret = pyotp.random_base32()
    if factor is None:
        db.add(MfaFactor(id=uuid4(), user_id=user.id, factor_type="totp", secret_encrypted=secret))
    else:
        factor.secret_encrypted = secret
        factor.confirmed_at = None
        factor.last_used_counter = None
    await db.commit()
    private = await db.get(UserPrivateData, user.id)
    account_name = (
        private.email_encrypted if private and private.email_encrypted else str(user.public_id)
    )
    uri = pyotp.TOTP(secret).provisioning_uri(name=account_name, issuer_name="Zooffer")
    return secret, uri


async def confirm_totp(db: AsyncSession, user: User, code: str, *, commit: bool = True) -> None:
    user = await _lock_active_user(db, user.id)
    factor = await db.scalar(
        select(MfaFactor)
        .where(
            MfaFactor.user_id == user.id,
            MfaFactor.factor_type == "totp",
            MfaFactor.confirmed_at.is_(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if factor is None:
        raise ValidationAppError(
            "Сначала создайте секрет двухфакторной аутентификации", code="mfa_not_started"
        )
    matched = _matching_totp_counter(factor.secret_encrypted, code)
    if matched is None:
        raise ValidationAppError("Неверный код подтверждения", code="invalid_mfa")
    factor.confirmed_at = utcnow()
    factor.last_used_counter = matched
    user.mfa_enabled = True
    # Other existing sessions must perform a fresh step-up after enrollment.
    await db.execute(
        update(UserSession).where(UserSession.user_id == user.id).values(mfa_verified_at=None)
    )
    if commit:
        await db.commit()


async def disable_totp(db: AsyncSession, user: User, code: str, *, commit: bool = True) -> None:
    user = await _lock_active_user(db, user.id)
    if is_staff(user):
        raise ForbiddenError(
            "Для сотрудников двухфакторная аутентификация обязательна", code="mfa_required"
        )
    factor = await db.scalar(
        select(MfaFactor)
        .where(
            MfaFactor.user_id == user.id,
            MfaFactor.factor_type == "totp",
            MfaFactor.confirmed_at.is_not(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if factor is None:
        raise ValidationAppError("Двухфакторная аутентификация не включена", code="mfa_not_enabled")
    matched = _matching_totp_counter(factor.secret_encrypted, code)
    if matched is None or (
        factor.last_used_counter is not None and matched <= factor.last_used_counter
    ):
        raise ValidationAppError("Неверный код подтверждения", code="invalid_mfa")
    await db.delete(factor)
    user.mfa_enabled = False
    await db.execute(
        update(UserSession).where(UserSession.user_id == user.id).values(mfa_verified_at=None)
    )
    if commit:
        await db.commit()


async def create_session(
    db: AsyncSession,
    user: User,
    *,
    ip_hash: str | None = None,
    user_agent: str | None = None,
    device_label: str | None = None,
    mfa_verified: bool = False,
    commit: bool = True,
) -> SessionBundle:
    token = generate_token(32)
    now = utcnow()
    session = UserSession(
        id=uuid4(),
        user_id=user.id,
        token_hash=hash_session_token(token),
        ip_hash=ip_hash,
        user_agent=(user_agent or "")[:255] or None,
        device_label=(device_label or "")[:120] or None,
        last_seen_at=now,
        idle_expires_at=now + timedelta(days=settings.session_idle_days),
        absolute_expires_at=now + timedelta(days=settings.session_absolute_days),
        mfa_verified_at=now if user.mfa_enabled and mfa_verified else None,
    )
    db.add(session)
    if commit:
        await db.commit()
    return SessionBundle(user=user, token=token, csrf_token=csrf_token_for(token), session=session)


async def rotate_session(
    db: AsyncSession, auth: AuthContext, *, mfa_verified: bool
) -> SessionBundle:
    """Rotate the token on step-up/privilege change in the same transaction."""
    user = await _lock_active_user(db, auth.user.id)
    now = utcnow()
    session = await db.scalar(
        select(UserSession)
        .where(
            UserSession.id == auth.session.id,
            UserSession.user_id == user.id,
            UserSession.token_hash == hash_session_token(auth.token),
            UserSession.revoked_at.is_(None),
            UserSession.idle_expires_at > now,
            UserSession.absolute_expires_at > now,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if session is None:
        raise UnauthorizedError("Сессия недоступна", code="authentication_required")
    token = generate_token(32)
    session.token_hash = hash_session_token(token)
    session.mfa_verified_at = now if user.mfa_enabled and mfa_verified else None
    await db.commit()
    return SessionBundle(user=user, token=token, csrf_token=csrf_token_for(token), session=session)


async def create_telegram_session(
    db: AsyncSession,
    user: User,
    *,
    proof: str,
    kind: str,
    existing_token: str | None,
    ip_hash: str | None,
) -> SessionBundle:
    """Consume a verified signed proof once; identical proof + same cookie is idempotent."""
    if kind not in {"login", "miniapp"}:
        raise UnauthorizedError("Не удалось подтвердить вход", code="telegram_invalid")
    user = await _lock_active_user(db, user.id)
    now = utcnow()
    await db.execute(
        delete(AuthToken).where(
            AuthToken.purpose == "telegram_replay",
            AuthToken.expires_at <= now,
        )
    )
    digest = hash_link_token(f"telegram:{kind}:{proof}")
    stmt = pg_insert(AuthToken).values(
        id=uuid4(),
        user_id=user.id,
        purpose="telegram_replay",
        token_hash=digest,
        expires_at=now + timedelta(seconds=settings.telegram_auth_max_age_seconds + 60),
        used_at=now,
    )
    inserted = await db.scalar(
        stmt.on_conflict_do_nothing(index_elements=[AuthToken.token_hash]).returning(AuthToken.id)
    )
    if inserted is None:
        if existing_token:
            existing = await resolve_session(db, existing_token)
            if existing is not None and existing.user.id == user.id:
                await db.commit()
                return SessionBundle(
                    user=existing.user,
                    token=existing.token,
                    csrf_token=csrf_token_for(existing.token),
                    session=existing.session,
                )
        raise UnauthorizedError(
            "Данные Telegram уже использованы. Откройте вход заново.",
            code="telegram_replay",
        )
    return await create_session(db, user, ip_hash=ip_hash, mfa_verified=False)


async def resolve_session(db: AsyncSession, token: str) -> AuthContext | None:
    if not token or len(token) > 200:
        return None
    now = utcnow()
    row = await db.execute(
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(
            UserSession.token_hash == hash_session_token(token),
            UserSession.revoked_at.is_(None),
            UserSession.idle_expires_at > now,
            UserSession.absolute_expires_at > now,
            User.status == UserStatus.ACTIVE,
        )
    )
    found = row.first()
    if not found:
        return None
    session, user = found
    if (now - session.last_seen_at).total_seconds() > 60:
        session.last_seen_at = now
        session.idle_expires_at = now + timedelta(days=settings.session_idle_days)
        await db.commit()
    return AuthContext(user=user, session=session, token=token)


async def revoke_session(db: AsyncSession, session: UserSession, reason: str = "logout") -> None:
    session.revoked_at = utcnow()
    session.revoked_reason = reason
    await db.commit()


async def revoke_all_sessions(
    db: AsyncSession, user_id: UUID, reason: str, *, commit: bool = True
) -> None:
    await db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow(), revoked_reason=reason)
    )
    if commit:
        await db.commit()


async def _get_identity(
    db: AsyncSession, provider: str, provider_user_id: str
) -> AuthIdentity | None:
    identity: AuthIdentity | None = await db.scalar(
        select(AuthIdentity).where(
            AuthIdentity.provider == provider,
            AuthIdentity.provider_user_id == provider_user_id,
        )
    )
    return identity


async def authenticate_telegram_login(db: AsyncSession, payload: dict[str, object]) -> User:
    try:
        data = verify_telegram_login(
            payload,
            settings.telegram_bot_token,
            max_age_seconds=settings.telegram_auth_max_age_seconds,
        )
    except TelegramAuthError as exc:
        raise UnauthorizedError(
            "Не удалось подтвердить вход через Telegram", code="telegram_invalid"
        ) from exc
    telegram_id = str(data["id"])
    identity = await _get_identity(db, AuthProvider.TELEGRAM, telegram_id)
    if identity:
        user = await db.get(User, identity.user_id)
        if user is None or user.status != UserStatus.ACTIVE:
            raise ForbiddenError("Аккаунт недоступен", code="account_inactive")
        return user
    if (
        await db.scalar(
            select(AuthToken.id).where(
                AuthToken.token_hash == hash_link_token(f"telegram:login:{payload['hash']}")
            )
        )
        is not None
    ):
        raise UnauthorizedError("Данные Telegram уже использованы", code="telegram_replay")
    return await _create_telegram_user(db, telegram_id, channel="telegram_login")


async def authenticate_telegram_init_data(db: AsyncSession, init_data: str) -> User:
    try:
        data = verify_telegram_init_data(
            init_data,
            settings.telegram_bot_token,
            max_age_seconds=settings.telegram_auth_max_age_seconds,
        )
    except TelegramAuthError as exc:
        raise UnauthorizedError(
            "Не удалось подтвердить данные Telegram", code="telegram_invalid"
        ) from exc
    tg_user = data["user"]
    telegram_id = str(tg_user["id"])
    identity = await _get_identity(db, AuthProvider.TELEGRAM, telegram_id)
    if identity:
        user = await db.get(User, identity.user_id)
        if user is None or user.status != UserStatus.ACTIVE:
            raise ForbiddenError("Аккаунт недоступен", code="account_inactive")
        return user
    from urllib.parse import parse_qsl

    proof = dict(parse_qsl(init_data, keep_blank_values=True))["hash"]
    if (
        await db.scalar(
            select(AuthToken.id).where(
                AuthToken.token_hash == hash_link_token(f"telegram:miniapp:{proof}")
            )
        )
        is not None
    ):
        raise UnauthorizedError("Данные Telegram уже использованы", code="telegram_replay")
    return await _create_telegram_user(db, telegram_id, channel="telegram_miniapp")


async def _create_telegram_user(
    db: AsyncSession, telegram_id: str, *, channel: str = "telegram"
) -> User:
    user = User(public_id=uuid4(), status=UserStatus.ACTIVE, role=UserRole.USER)
    db.add(user)
    await db.flush()
    db.add(Profile(user_id=user.id))
    db.add(UserPrivateData(user_id=user.id))
    db.add(
        AuthIdentity(
            id=uuid4(),
            user_id=user.id,
            provider=AuthProvider.TELEGRAM,
            provider_user_id=telegram_id,
        )
    )
    # Signed identity is not consent. This provisional account can authenticate
    # but must explicitly accept current terms, privacy and age before onboarding.
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        existing = await _get_identity(db, AuthProvider.TELEGRAM, telegram_id)
        if existing is not None:
            return await _lock_active_user(db, existing.user_id)
        raise ConflictError("Не удалось создать аккаунт", code="telegram_conflict") from exc
    await db.refresh(user)
    return user


async def create_telegram_bot_user(
    db: AsyncSession,
    *,
    telegram_id: str,
    public_first_name: str,
    accepted_terms: bool,
    accepted_privacy: bool,
    confirm_adult: bool,
    channel: str = "telegram",
) -> User:
    """Resolve or complete a consented bot-first account; never copy private Telegram fields."""
    if not accepted_terms or not accepted_privacy or not confirm_adult:
        raise ValidationAppError(
            "Примите условия, политику конфиденциальности и подтвердите возраст 18+",
            code="consent_required",
        )
    from zooffer.core.utils import validate_display_name

    try:
        name = validate_display_name(public_first_name, field="Имя")
    except ValueError as exc:
        raise ValidationAppError("Укажите корректное публичное имя", code="invalid_name") from exc
    identity = await _get_identity(db, AuthProvider.TELEGRAM, telegram_id)
    if identity is not None:
        user = await _lock_active_user(db, identity.user_id)
        if await is_onboarded(db, user):
            return user
        return await update_profile(
            db,
            user,
            first_name=name,
            last_name=None,
            city_id=None,
            accepted_terms=True,
            accepted_privacy=True,
            confirm_adult=True,
            channel=channel,
        )
    user = User(
        public_id=uuid4(),
        status=UserStatus.ACTIVE,
        role=UserRole.USER,
        onboarding_completed_at=utcnow(),
    )
    db.add(user)
    await db.flush()
    db.add(Profile(user_id=user.id, public_first_name=name))
    db.add(UserPrivateData(user_id=user.id))
    db.add(
        AuthIdentity(
            id=uuid4(),
            user_id=user.id,
            provider=AuthProvider.TELEGRAM,
            provider_user_id=telegram_id,
        )
    )
    await _record_required_consents(db, user.id, channel=channel)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Не удалось создать аккаунт", code="telegram_conflict") from exc
    await db.refresh(user)
    return user


async def find_telegram_user(db: AsyncSession, telegram_id: str) -> User | None:
    identity = await _get_identity(db, AuthProvider.TELEGRAM, telegram_id)
    if identity is None:
        return None
    return await db.get(User, identity.user_id)


async def create_link_token(db: AsyncSession, user_id: UUID) -> tuple[str, datetime]:
    await _lock_active_user(db, user_id)
    raw = generate_token(24)
    now = utcnow()
    expires_at = now + timedelta(minutes=15)
    # A fresh link replaces outstanding links for the account.
    await db.execute(
        update(AccountLinkToken)
        .where(AccountLinkToken.user_id == user_id, AccountLinkToken.used_at.is_(None))
        .values(used_at=now)
    )
    db.add(
        AccountLinkToken(
            id=uuid4(), user_id=user_id, token_hash=hash_link_token(raw), expires_at=expires_at
        )
    )
    await db.commit()
    return raw, expires_at


async def confirm_link_token(db: AsyncSession, *, raw_token: str, telegram_id: str) -> User:
    digest = hash_link_token(raw_token)
    candidate = await db.scalar(
        select(AccountLinkToken.user_id).where(AccountLinkToken.token_hash == digest)
    )
    if candidate is None:
        raise ValidationAppError(
            "Ссылка для привязки недействительна или истекла", code="link_token_invalid"
        )
    user = await _lock_active_user(db, candidate)
    token = await db.scalar(
        select(AccountLinkToken)
        .where(
            AccountLinkToken.token_hash == digest,
            AccountLinkToken.used_at.is_(None),
            AccountLinkToken.expires_at > utcnow(),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if token is None:
        raise ValidationAppError(
            "Ссылка для привязки недействительна или истекла", code="link_token_invalid"
        )
    existing = await _get_identity(db, AuthProvider.TELEGRAM, telegram_id)
    if existing and existing.user_id != token.user_id:
        raise ConflictError(
            "Этот Telegram уже привязан к другому аккаунту. "
            "Обратитесь в поддержку для объединения.",
            code="telegram_already_linked",
        )
    if existing is None:
        db.add(
            AuthIdentity(
                id=uuid4(),
                user_id=token.user_id,
                provider=AuthProvider.TELEGRAM,
                provider_user_id=telegram_id,
            )
        )
    token.used_at = utcnow()
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "Этот Telegram уже привязан к другому аккаунту", code="telegram_already_linked"
        ) from exc
    return user


async def _lock_auth_token(
    db: AsyncSession, *, raw_token: str, purpose: str
) -> tuple[User, AuthToken]:
    digest = hash_link_token(raw_token)
    candidate = await db.scalar(
        select(AuthToken.user_id).where(
            AuthToken.token_hash == digest, AuthToken.purpose == purpose
        )
    )
    if candidate is None:
        raise ValidationAppError("Ссылка недействительна или истекла", code="token_invalid")
    try:
        user = await _lock_active_user(db, candidate)
    except ForbiddenError as exc:
        raise ValidationAppError(
            "Ссылка недействительна или истекла", code="token_invalid"
        ) from exc
    token = await db.scalar(
        select(AuthToken)
        .where(
            AuthToken.token_hash == digest,
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
            AuthToken.expires_at > utcnow(),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if token is None:
        raise ValidationAppError("Ссылка недействительна или истекла", code="token_invalid")
    return user, token


async def request_password_reset(db: AsyncSession, email: str) -> None:
    """Always succeeds from the caller's perspective (enumeration-resistant)."""
    user = await find_user_by_email(db, email)
    if user is None or user.status != UserStatus.ACTIVE:
        return
    try:
        user = await _lock_active_user(db, user.id)
    except ForbiddenError:
        return
    raw = generate_token(32)
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == "password_reset",
            AuthToken.used_at.is_(None),
        )
        .values(used_at=utcnow())
    )
    db.add(
        AuthToken(
            id=uuid4(),
            user_id=user.id,
            purpose="password_reset",
            token_hash=hash_link_token(raw),
            expires_at=utcnow() + timedelta(hours=1),
        )
    )
    await db.commit()
    sender = get_email_sender()
    await sender.send(
        to=email,
        subject="Zooffer — восстановление пароля",
        body=(
            "Чтобы задать новый пароль, откройте ссылку (действует 1 час):\n"
            f"{settings.app_base_url}/reset-password?token={raw}\n\n"
            "Если вы не запрашивали восстановление, просто проигнорируйте письмо."
        ),
    )


async def reset_password(db: AsyncSession, *, raw_token: str, new_password: str) -> None:
    if await is_breached_password(new_password):
        raise ValidationAppError(
            "Этот пароль встречался в утечках. Выберите другой пароль.", code="weak_password"
        )
    user, token = await _lock_auth_token(db, raw_token=raw_token, purpose="password_reset")
    credential = await db.get(Credential, user.id)
    if credential is None:
        raise ValidationAppError("Для аккаунта не настроен пароль", code="password_not_set")
    credential.password_hash = hash_password(new_password)
    credential.password_changed_at = utcnow()
    token.used_at = utcnow()
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == "password_reset",
            AuthToken.used_at.is_(None),
        )
        .values(used_at=utcnow())
    )
    await revoke_all_sessions(db, user.id, "password_reset", commit=False)
    await db.commit()


async def issue_email_verification(db: AsyncSession, user: User, email: str) -> None:
    user = await _lock_active_user(db, user.id)
    raw = generate_token(32)
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == "email_verify",
            AuthToken.used_at.is_(None),
        )
        .values(used_at=utcnow())
    )
    db.add(
        AuthToken(
            id=uuid4(),
            user_id=user.id,
            purpose="email_verify",
            token_hash=hash_link_token(raw),
            expires_at=utcnow() + timedelta(days=2),
        )
    )
    await db.commit()
    sender = get_email_sender()
    await sender.send(
        to=email,
        subject="Zooffer — подтвердите почту",
        body=(
            "Подтвердите адрес электронной почты (ссылка действует 2 дня):\n"
            f"{settings.app_base_url}/verify-email?token={raw}"
        ),
    )


async def verify_email(db: AsyncSession, raw_token: str) -> User:
    user, token = await _lock_auth_token(db, raw_token=raw_token, purpose="email_verify")
    user.email_verified_at = utcnow()
    token.used_at = utcnow()
    await db.commit()
    return user


async def get_self_view(
    db: AsyncSession, user: User, session: UserSession | None = None
) -> UserSelfView:
    profile = await db.get(Profile, user.id)
    private = await db.get(UserPrivateData, user.id)
    mfa_verified = bool(user.mfa_enabled and session and session.mfa_verified_at)
    return UserSelfView(
        public_id=user.public_id,
        email=private.email_encrypted if private else None,
        role=user.role,
        first_name=profile.public_first_name if profile else None,
        last_name=profile.public_last_name if profile else None,
        city_id=profile.city_id if profile else None,
        onboarding_completed=await is_onboarded(db, user),
        mfa_enabled=user.mfa_enabled,
        mfa_required=bool(user.mfa_enabled and not mfa_verified),
        mfa_verified=mfa_verified,
        created_at=user.created_at,
    )


async def update_profile(
    db: AsyncSession,
    user: User,
    *,
    first_name: str,
    last_name: str | None,
    city_id: int | None,
    accepted_terms: bool | None = None,
    accepted_privacy: bool | None = None,
    confirm_adult: bool | None = None,
    channel: str = "web",
    ip_hash: str | None = None,
) -> User:
    user = await _lock_active_user(db, user.id)
    if not await is_onboarded(db, user):
        if accepted_terms is not True or accepted_privacy is not True or confirm_adult is not True:
            raise ValidationAppError(
                "Примите условия, политику конфиденциальности и подтвердите возраст 18+",
                code="consent_required",
            )
        await _record_required_consents(db, user.id, channel=channel, ip_hash=ip_hash)
    await _validate_city(db, city_id)
    profile = await db.get(Profile, user.id)
    if profile is None:
        profile = Profile(user_id=user.id)
        db.add(profile)
    profile.public_first_name = first_name
    profile.public_last_name = last_name
    profile.city_id = city_id
    user.onboarding_completed_at = user.onboarding_completed_at or utcnow()
    await db.commit()
    return user


async def change_password(db: AsyncSession, user: User, current: str, new: str) -> None:
    user = await _lock_active_user(db, user.id)
    credential = await db.get(Credential, user.id)
    if credential is None or not verify_password(current, credential.password_hash):
        raise UnauthorizedError("Текущий пароль указан неверно", code="invalid_password")
    if await is_breached_password(new):
        raise ValidationAppError("Выберите более надёжный пароль", code="weak_password")
    credential.password_hash = hash_password(new)
    credential.password_changed_at = utcnow()
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == "password_reset",
            AuthToken.used_at.is_(None),
        )
        .values(used_at=utcnow())
    )
    await revoke_all_sessions(db, user.id, "password_changed", commit=False)
    await db.commit()


def is_staff(user: User) -> bool:
    return user.role in {role.value for role in STAFF_ROLES}


async def ensure_email_verification_allowed(db: AsyncSession, user: User) -> None:
    private = await db.get(UserPrivateData, user.id)
    if private is None or not private.email_hash:
        return
    if user.email_verified_at is None:
        raise ForbiddenError(
            "Подтвердите электронную почту, чтобы продолжить", code="email_not_verified"
        )
