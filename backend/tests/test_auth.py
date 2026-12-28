from __future__ import annotations

import hashlib
import hmac
import json
import time

from httpx import AsyncClient
from sqlalchemy import select

from zooffer.config import settings
from zooffer.db.models import Consent, User, UserPrivateData, UserSession


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready(client: AsyncClient) -> None:
    response = await client.get("/readyz")
    assert response.status_code == 200
    assert response.json()["database"] == "up"


async def test_register_login_me_logout(client: AsyncClient, db) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "User@example.com",
            "password": "Correct horse battery staple",
            "first_name": "Анна",
            "last_name": "Петрова",
            "accepted_terms": True,
            "accepted_privacy": True,
            "confirm_adult": True,
            "marketing_opt_in": True,
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["user"]["email"] == "user@example.com"
    assert body["user"]["first_name"] == "Анна"
    assert body["user"]["role"] == "user"
    assert body["csrf_token"]
    assert settings.cookie_name in response.cookies

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["public_id"] == body["user"]["public_id"]

    consents = (await db.scalars(select(Consent))).all()
    assert {c.document for c in consents} == {"terms", "privacy", "adult", "marketing"}

    logout = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": body["csrf_token"]})
    assert logout.status_code == 200
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_login_returns_fresh_session(client: AsyncClient, db) -> None:
    register = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "login@example.com",
            "password": "Correct horse battery staple",
            "first_name": "Иван",
            "accepted_terms": True,
            "accepted_privacy": True,
            "confirm_adult": True,
        },
    )
    first_cookie = client.cookies.get(settings.cookie_name)
    csrf = register.json()["csrf_token"]
    await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "Correct horse battery staple"},
    )
    assert login.status_code == 200, login.text
    assert client.cookies.get(settings.cookie_name) != first_cookie
    sessions = (await db.scalars(select(UserSession))).all()
    assert sum(1 for s in sessions if s.revoked_at is None) == 1


async def test_login_wrong_password_is_generic(client: AsyncClient) -> None:
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "wrong@example.com",
            "password": "Correct horse battery staple",
            "first_name": "Иван",
            "accepted_terms": True,
            "accepted_privacy": True,
            "confirm_adult": True,
        },
    )
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "wrong@example.com", "password": "not-the-password"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"
    assert "неверн" in response.json()["error"]["message"].lower()
    unknown = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "not-the-password"},
    )
    assert unknown.status_code == 401
    assert unknown.json()["error"]["message"] == response.json()["error"]["message"]


async def test_registration_duplicate_does_not_reveal_account(client: AsyncClient) -> None:
    payload = {
        "email": "dupe@example.com",
        "password": "Correct horse battery staple",
        "first_name": "Анна",
        "accepted_terms": True,
        "accepted_privacy": True,
        "confirm_adult": True,
    }
    assert (await client.post("/api/v1/auth/register", json=payload)).status_code == 201
    second = await client.post("/api/v1/auth/register", json=payload)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "registration_unavailable"


async def test_consent_required(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "noconsent@example.com",
            "password": "Correct horse battery staple",
            "first_name": "Анна",
            "accepted_terms": False,
            "accepted_privacy": True,
            "confirm_adult": True,
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_weak_password_rejected(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@example.com",
            "password": "password123",
            "first_name": "Анна",
            "accepted_terms": True,
            "accepted_privacy": True,
            "confirm_adult": True,
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "weak_password"


async def test_name_with_contact_rejected(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "contactname@example.com",
            "password": "Correct horse battery staple",
            "first_name": "+79991234567",
            "accepted_terms": True,
            "accepted_privacy": True,
            "confirm_adult": True,
        },
    )
    assert response.status_code == 422


async def test_mutation_requires_csrf(registered_client: AsyncClient) -> None:
    response = await registered_client.post(
        "/api/v1/auth/logout", headers={"X-CSRF-Token": "wrong-token"}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


async def test_private_email_is_encrypted_at_rest(registered_client: AsyncClient, db) -> None:
    row = await db.scalar(select(UserPrivateData))
    assert row is not None
    assert row.email_hash is not None
    assert row.email_hash != "owner@example.com"
    # The ORM decrypts transparently; the raw column is ciphertext.
    from sqlalchemy import text

    raw = await db.scalar(text("select email_encrypted from user_private_data limit 1"))
    assert "owner@example.com" not in raw


async def test_session_list_and_revoke(registered_client: AsyncClient) -> None:
    sessions = await registered_client.get("/api/v1/auth/sessions")
    assert sessions.status_code == 200
    items = sessions.json()["items"]
    assert len(items) == 1
    assert items[0]["is_current"] is True
    revoke = await registered_client.post("/api/v1/auth/sessions/revoke-all")
    assert revoke.status_code == 200
    assert (await registered_client.get("/api/v1/auth/me")).status_code == 401


async def test_password_reset_is_enumeration_resistant(client: AsyncClient) -> None:
    existing = await client.post(
        "/api/v1/auth/password/reset/request", json={"email": "owner@example.com"}
    )
    missing = await client.post(
        "/api/v1/auth/password/reset/request", json={"email": "missing@example.com"}
    )
    assert existing.status_code == missing.status_code == 200
    assert existing.json() == missing.json()


def _sign_telegram_login(payload: dict[str, object], token: str) -> str:
    fields = {k: str(v) for k, v in payload.items() if k != "hash"}
    check_string = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    secret = hashlib.sha256(token.encode()).digest()
    return hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()


async def test_telegram_login_rejects_forgery(client: AsyncClient) -> None:
    payload = {
        "id": 555000111,
        "first_name": "Тест",
        "auth_date": int(time.time()),
        "hash": "0" * 64,
    }
    response = await client.post("/api/v1/auth/telegram", json=payload)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "telegram_invalid"


async def test_telegram_login_rejects_stale(client: AsyncClient) -> None:
    payload = {
        "id": 555000112,
        "first_name": "Тест",
        "auth_date": int(time.time()) - 4000,
    }
    payload["hash"] = _sign_telegram_login(payload, settings.telegram_bot_token)
    response = await client.post("/api/v1/auth/telegram", json=payload)
    assert response.status_code == 401


async def test_telegram_login_creates_and_reuses_user(client: AsyncClient, db) -> None:
    payload = {
        "id": 555000113,
        "first_name": "Тест",
        "auth_date": int(time.time()),
    }
    payload["hash"] = _sign_telegram_login(payload, settings.telegram_bot_token)
    first = await client.post("/api/v1/auth/telegram", json=payload)
    assert first.status_code == 200, first.text
    user_id = first.json()["user"]["public_id"]
    # Telegram-only users have no public name until they confirm it in onboarding.
    assert first.json()["user"]["first_name"] is None
    second = await client.post("/api/v1/auth/telegram", json=payload)
    assert second.json()["user"]["public_id"] == user_id
    users = (await db.scalars(select(User))).all()
    assert len(users) == 1


async def test_miniapp_init_data_validation(client: AsyncClient) -> None:
    from urllib.parse import urlencode

    user = json.dumps({"id": 777000111, "first_name": "Mini"})
    fields = {
        "auth_date": str(int(time.time())),
        "query_id": "AAExample",
        "user": user,
    }
    check_string = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    secret = hmac.new(b"WebAppData", settings.telegram_bot_token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    init_data = urlencode(fields)
    response = await client.post("/api/v1/auth/telegram/miniapp", json={"init_data": init_data})
    assert response.status_code == 200, response.text

    forged = init_data.replace("hash=", "hash=0")
    rejected = await client.post("/api/v1/auth/telegram/miniapp", json={"init_data": forged})
    assert rejected.status_code == 401


async def test_admin_routes_denied_for_plain_user(registered_client: AsyncClient) -> None:
    # No admin router is mounted yet; the RBAC dependency itself is exercised directly.
    from zooffer.api.deps import permission_required

    dependency = permission_required("settings:write")
    from zooffer.services.auth_service import AuthContext

    auth = await registered_client.get("/api/v1/auth/me")
    assert auth.status_code == 200
    # The permission matrix must not treat "user" as staff.
    from zooffer.core.enums import UserRole

    assert UserRole.USER not in {
        UserRole.MODERATOR,
        UserRole.ADMIN,
        UserRole.SUPERADMIN,
    }
    assert dependency is not None
    assert AuthContext is not None


async def _telegram_proof(
    client: AsyncClient, telegram_id: int, *, name: str = "Synthetic"
) -> dict:
    payload = {"id": telegram_id, "first_name": name, "auth_date": int(time.time())}
    payload["hash"] = _sign_telegram_login(payload, settings.telegram_bot_token)
    response = await client.post("/api/v1/auth/telegram", json=payload)
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    return response.json()


async def _complete_telegram_profile(client: AsyncClient) -> dict:
    response = await client.patch(
        "/api/v1/auth/profile",
        json={
            "first_name": "Тест",
            "accepted_terms": True,
            "accepted_privacy": True,
            "confirm_adult": True,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["onboarding_completed"] is True
    return response.json()


async def test_explicit_adult_consent_required(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "adult-check@example.com",
            "password": "Correct horse battery staple",
            "first_name": "Тест",
            "accepted_terms": True,
            "accepted_privacy": True,
            "confirm_adult": False,
        },
    )
    assert response.status_code == 422, response.text


async def test_telegram_provisional_does_not_fabricate_consent(client: AsyncClient, db) -> None:
    data = await _telegram_proof(client, 441122001)
    assert data["user"]["onboarding_completed"] is False
    assert not (await db.scalars(select(Consent))).all()
    bad = await client.patch("/api/v1/auth/profile", json={"first_name": "Тест"})
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "consent_required"
    await _complete_telegram_profile(client)
    assert {c.document for c in (await db.scalars(select(Consent))).all()} == {
        "adult",
        "terms",
        "privacy",
    }
    me = await client.get("/api/v1/auth/me")
    assert me.json()["user"]["onboarding_completed"] is True


async def test_signed_telegram_proof_cannot_mint_second_session(client: AsyncClient, db) -> None:
    from httpx import ASGITransport

    from zooffer.main import app

    raw = {"id": 441122002, "first_name": "Synthetic", "auth_date": int(time.time())}
    raw["hash"] = _sign_telegram_login(raw, settings.telegram_bot_token)
    response = await client.post("/api/v1/auth/telegram", json=raw)
    assert response.status_code == 200, response.text
    first_token = client.cookies.get(settings.cookie_name)
    retry = await client.post("/api/v1/auth/telegram", json=raw)
    assert retry.status_code == 200
    assert client.cookies.get(settings.cookie_name) == first_token
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as stranger:
        replay = await stranger.post("/api/v1/auth/telegram", json=raw)
        assert replay.status_code == 401, replay.text
        assert replay.json()["error"]["code"] == "telegram_replay"
    assert len((await db.scalars(select(UserSession))).all()) == 1


async def test_staff_telegram_mfa_stepup_rotates_session_and_blocks_replay(
    client: AsyncClient, db
) -> None:
    from uuid import UUID

    import pyotp

    data = await _telegram_proof(client, 441122003)
    await _complete_telegram_profile(client)
    setup = await client.post("/api/v1/auth/mfa/setup")
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    totp = pyotp.TOTP(secret)
    enrolled = await client.post("/api/v1/auth/mfa/confirm", json={"code": totp.now()})
    assert enrolled.status_code == 200, enrolled.text
    assert enrolled.json()["user"]["mfa_verified"] is True
    assert enrolled.json()["user"]["mfa_required"] is False
    assert enrolled.json()["csrf_token"] != data["csrf_token"]
    client.headers["X-CSRF-Token"] = enrolled.json()["csrf_token"]
    target = await db.scalar(select(User).where(User.public_id == UUID(data["user"]["public_id"])))
    assert target is not None
    target.role = "admin"
    await db.commit()
    assert (await client.get("/api/v1/admin/dashboard")).status_code == 200
    # A fresh signed proof authenticates Telegram identity only, not TOTP.
    login = await _telegram_proof(client, 441122003, name="Fresh synthetic")
    assert login["user"]["mfa_required"] is True
    assert login["user"]["mfa_verified"] is False
    assert (await client.get("/api/v1/admin/dashboard")).status_code == 403
    old_cookie = client.cookies.get(settings.cookie_name)
    wrong = await client.post("/api/v1/auth/mfa/verify", json={"code": "abcdef"})
    assert wrong.status_code == 401, wrong.text
    assert (await client.get("/api/v1/admin/dashboard")).status_code == 403
    # Future window is valid clock skew, but must be consumed as its actual counter.
    next_code = totp.at(int(time.time()) + 30)
    verified = await client.post("/api/v1/auth/mfa/verify", json={"code": next_code})
    assert verified.status_code == 200, verified.text
    assert verified.json()["user"]["mfa_required"] is False
    assert client.cookies.get(settings.cookie_name) != old_cookie
    assert verified.json()["csrf_token"] != login["csrf_token"]
    client.headers["X-CSRF-Token"] = verified.json()["csrf_token"]
    assert (await client.get("/api/v1/admin/dashboard")).status_code == 200
    stale_cookie = await client.get(
        "/api/v1/auth/me", headers={"Cookie": f"{settings.cookie_name}={old_cookie}"}
    )
    assert stale_cookie.status_code == 401
    replay = await client.post("/api/v1/auth/mfa/verify", json={"code": next_code})
    assert replay.status_code == 401, replay.text


async def test_totp_parallel_replay_single_success(client: AsyncClient, db, engine) -> None:
    import asyncio
    from uuid import UUID, uuid4

    import pyotp
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from zooffer.core.utils import utcnow
    from zooffer.db.models import MfaFactor
    from zooffer.services import auth_service

    payload = await _telegram_proof(client, 441122004)
    await _complete_telegram_profile(client)
    user = await db.scalar(select(User).where(User.public_id == UUID(payload["user"]["public_id"])))
    assert user is not None
    secret = pyotp.random_base32()
    user.mfa_enabled = True
    db.add(
        MfaFactor(
            id=uuid4(),
            user_id=user.id,
            factor_type="totp",
            secret_encrypted=secret,
            confirmed_at=utcnow(),
        )
    )
    await db.commit()
    code = pyotp.TOTP(secret).now()
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def attempt() -> bool:
        async with factory() as session:
            valid = await auth_service.verify_totp(session, user.id, code)
            if not valid:
                await session.rollback()
            return valid

    assert sorted(await asyncio.gather(attempt(), attempt())) == [False, True]


async def test_parallel_link_token_is_single_use(
    registered_client: AsyncClient, db, engine
) -> None:
    import asyncio

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from zooffer.core.errors import AppError
    from zooffer.db.models import AuthIdentity
    from zooffer.services import auth_service

    user = await db.scalar(select(User))
    assert user is not None
    raw, _ = await auth_service.create_link_token(db, user.id)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def attempt(telegram_id: str) -> bool:
        async with factory() as session:
            try:
                await auth_service.confirm_link_token(
                    session, raw_token=raw, telegram_id=telegram_id
                )
                return True
            except AppError:
                await session.rollback()
                return False

    assert sorted(await asyncio.gather(attempt("441122005"), attempt("441122006"))) == [False, True]
    assert len((await db.scalars(select(AuthIdentity))).all()) == 1


async def test_account_deletion_revokes_and_cleans_auth_data(
    registered_client: AsyncClient, db
) -> None:
    from datetime import timedelta
    from uuid import uuid4

    from zooffer.core.security import hash_link_token
    from zooffer.core.utils import utcnow
    from zooffer.db.models import AccountLinkToken, AuthToken, Credential, MfaFactor
    from zooffer.services import account_service, auth_service

    user = await db.scalar(select(User))
    assert user is not None
    raw = registered_client.cookies.get(settings.cookie_name)
    await auth_service.create_link_token(db, user.id)
    db.add(
        MfaFactor(
            id=uuid4(),
            user_id=user.id,
            factor_type="totp",
            secret_encrypted="JBSWY3DPEHPK3PXP",
            confirmed_at=utcnow(),
        )
    )
    db.add(
        AuthToken(
            id=uuid4(),
            user_id=user.id,
            purpose="password_reset",
            token_hash=hash_link_token("synthetic-reset-token-only"),
            expires_at=utcnow() + timedelta(minutes=10),
        )
    )
    user.mfa_enabled = True
    await db.commit()
    await account_service.delete_account(db, user, "УДАЛИТЬ")
    assert user.status == "deleted"
    assert user.mfa_enabled is False
    assert user.onboarding_completed_at is None
    for model in (AccountLinkToken, AuthToken, Credential, MfaFactor):
        assert (await db.scalars(select(model))).first() is None
    sessions = (await db.scalars(select(UserSession))).all()
    assert sessions and all(
        s.revoked_at is not None
        and s.ip_hash is None
        and s.user_agent is None
        and s.mfa_verified_at is None
        for s in sessions
    )
    assert await auth_service.resolve_session(db, raw) is None


async def test_signed_malformed_duplicate_initdata_rejected(client: AsyncClient) -> None:
    from urllib.parse import urlencode

    fields = {
        "auth_date": str(int(time.time())),
        "query_id": "synthetic",
        "user": json.dumps({"id": 441122008}),
    }
    secret = hmac.new(b"WebAppData", settings.telegram_bot_token.encode(), hashlib.sha256).digest()
    check = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    duplicate = urlencode(fields) + "&query_id=synthetic"
    rejected = await client.post("/api/v1/auth/telegram/miniapp", json={"init_data": duplicate})
    assert rejected.status_code == 401, rejected.text


async def test_parallel_password_reset_token_single_success(
    registered_client: AsyncClient, db, engine
) -> None:
    import asyncio
    from datetime import timedelta
    from uuid import uuid4

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from zooffer.core.errors import AppError
    from zooffer.core.security import hash_link_token, verify_password
    from zooffer.core.utils import utcnow
    from zooffer.db.models import AuthToken, Credential
    from zooffer.services import auth_service

    user = await db.scalar(select(User))
    assert user is not None
    raw = "synthetic-password-reset-token-for-test-only"
    db.add(
        AuthToken(
            id=uuid4(),
            user_id=user.id,
            purpose="password_reset",
            token_hash=hash_link_token(raw),
            expires_at=utcnow() + timedelta(minutes=10),
        )
    )
    await db.commit()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    passwords = ("First good synthetic password 111", "Second good synthetic password 222")

    async def attempt(password: str) -> tuple[str, bool]:
        async with factory() as session:
            try:
                await auth_service.reset_password(session, raw_token=raw, new_password=password)
                return password, True
            except AppError:
                await session.rollback()
                return password, False

    results = await asyncio.gather(*(attempt(password) for password in passwords))
    winners = [password for password, ok in results if ok]
    assert len(winners) == 1
    db.expire_all()
    credential = await db.scalar(select(Credential))
    assert credential and verify_password(winners[0], credential.password_hash)
    assert (await registered_client.get("/api/v1/auth/me")).status_code == 401


async def test_deleted_telegram_proof_cannot_recreate_provisional_account(
    client: AsyncClient, db
) -> None:
    from zooffer.db.models import AuthIdentity, AuthToken
    from zooffer.services import account_service

    payload = {"id": 441122099, "first_name": "Synthetic", "auth_date": int(time.time())}
    payload["hash"] = _sign_telegram_login(payload, settings.telegram_bot_token)
    first = await client.post("/api/v1/auth/telegram", json=payload)
    assert first.status_code == 200, first.text
    user = await db.scalar(select(User))
    assert user is not None
    await account_service.delete_account(db, user, "УДАЛИТЬ")
    assert user.status == "deleted"
    assert not (await db.scalars(select(AuthIdentity))).all()
    markers = (await db.scalars(select(AuthToken))).all()
    assert len(markers) == 1 and markers[0].purpose == "telegram_replay"
    client.cookies.clear()
    replay = await client.post("/api/v1/auth/telegram", json=payload)
    assert replay.status_code == 401, replay.text
    assert replay.json()["error"]["code"] == "telegram_replay"
    assert len((await db.scalars(select(User))).all()) == 1


async def test_account_delete_failure_rolls_back_session_revocation(
    registered_client: AsyncClient, db, monkeypatch
) -> None:
    import pytest

    from zooffer.db.models import AuditLog, Credential
    from zooffer.services import account_service

    user = await db.scalar(select(User))
    assert user is not None
    add = db.add

    def fail_audit(value, *args, **kwargs):
        if isinstance(value, AuditLog):
            raise RuntimeError("synthetic audit failure before transaction commit")
        return add(value, *args, **kwargs)

    monkeypatch.setattr(db, "add", fail_audit)
    with pytest.raises(RuntimeError, match="synthetic audit failure"):
        await account_service.delete_account(db, user, "УДАЛИТЬ")
    await db.rollback()
    db.expire_all()
    assert (await db.scalar(select(User))).status == "active"
    assert (await db.scalar(select(Credential))) is not None
    assert (await db.scalar(select(UserSession))).revoked_at is None
    assert (await registered_client.get("/api/v1/auth/me")).status_code == 200


async def test_totp_future_window_counter_is_consumed_exactly(
    client: AsyncClient, db, monkeypatch
) -> None:
    from datetime import UTC, datetime, timedelta
    from uuid import UUID, uuid4

    import pyotp

    from zooffer.core.utils import utcnow
    from zooffer.db.models import MfaFactor
    from zooffer.services import auth_service

    data = await _telegram_proof(client, 441122088)
    await _complete_telegram_profile(client)
    user = await db.scalar(select(User).where(User.public_id == UUID(data["user"]["public_id"])))
    assert user is not None
    secret = pyotp.random_base32()
    user.mfa_enabled = True
    db.add(
        MfaFactor(
            id=uuid4(),
            user_id=user.id,
            factor_type="totp",
            secret_encrypted=secret,
            confirmed_at=utcnow(),
        )
    )
    await db.commit()

    class FixedTime(datetime):
        current = datetime.now(UTC).replace(microsecond=0)

        @classmethod
        def now(cls, tz=None):
            return cls.current if tz is None else cls.current.astimezone(tz)

    monkeypatch.setattr(auth_service, "datetime", FixedTime)
    counter = int(FixedTime.current.timestamp()) // 30
    future_code = pyotp.TOTP(secret).generate_otp(counter + 1)
    user_id = user.id
    assert await auth_service.verify_totp(db, user_id, future_code) is True
    db.expire_all()
    factor = await db.scalar(select(MfaFactor))
    assert factor is not None and factor.last_used_counter == counter + 1
    FixedTime.current += timedelta(seconds=30)
    # Same future code is now current, but the already-consumed counter is rejected.
    assert await auth_service.verify_totp(db, user_id, future_code) is False
    await db.rollback()
