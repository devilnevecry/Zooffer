from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from uuid import UUID, uuid4

import pyotp
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from tests.helpers import register
from zooffer.config import settings
from zooffer.core.utils import utcnow
from zooffer.db.models import (
    PaymentEvent,
    PaymentOrder,
    Plan,
    Subscription,
    User,
)
from zooffer.main import app
from zooffer.services.payments import FakePaymentProvider


@asynccontextmanager
async def extra_client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as http_client:
        yield http_client


async def _plan(db, *, code: str = "plus", price: int = 39900) -> Plan:
    plan = Plan(
        id=uuid4(),
        code=code,
        name="Zooffer Плюс",
        description="Больше возможностей",
        price_kopecks=price,
        currency="RUB",
        stars_amount=None,
        period_days=30,
        entitlements=["unlimited_swipes", "undo"],
        is_active=True,
        sort_order=1,
        is_placeholder_price=False,
    )
    db.add(plan)
    await db.commit()
    return plan


async def _set_role(db, public_id: str, role: str) -> None:
    user = await db.scalar(select(User).where(User.public_id == UUID(public_id)))
    assert user is not None
    user.role = role
    await db.commit()


async def _create_paid_order(client: AsyncClient, plan_code: str) -> dict:
    created = await client.post("/api/v1/billing/orders", json={"plan_code": plan_code})
    assert created.status_code == 201, created.text
    order = created.json()
    confirmed = await client.post(f"/api/v1/billing/orders/{order['public_id']}/demo-confirm")
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "paid"
    return confirmed.json()


async def test_order_creation_demo_confirmation_and_idempotency(client: AsyncClient, db) -> None:
    await register(client, "buyer@example.com")
    await _plan(db)

    subscription = await client.get("/api/v1/billing/subscription")
    assert subscription.status_code == 200
    assert subscription.json()["payments_available"] is True
    assert subscription.json()["payments_demo"] is True

    created = await client.post("/api/v1/billing/orders", json={"plan_code": "plus"})
    assert created.status_code == 201, created.text
    order = created.json()
    assert order["amount_kopecks"] == 39900
    assert order["currency"] == "RUB"
    assert order["demo"] is True
    assert order["status"] in {"created", "pending"}
    assert order["confirmation_url"]

    # The same plan reuses a fresh order instead of creating duplicates.
    reused = await client.post("/api/v1/billing/orders", json={"plan_code": "plus"})
    assert reused.status_code == 201
    assert reused.json()["public_id"] == order["public_id"]

    confirmed = await client.post(f"/api/v1/billing/orders/{order['public_id']}/demo-confirm")
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "paid"

    again = await client.post(f"/api/v1/billing/orders/{order['public_id']}/demo-confirm")
    assert again.status_code == 200
    assert again.json()["status"] == "paid"

    current = await client.get("/api/v1/billing/subscription")
    body = current.json()
    assert body["status"] == "active"
    assert body["plan_code"] == "plus"
    assert body["entitlements"] == ["undo", "unlimited_swipes"]

    db.expire_all()
    event_count = await db.scalar(
        select(func.count())
        .select_from(PaymentEvent)
        .where(PaymentEvent.order_id == UUID(order["public_id"]))
    )
    assert event_count == 1
    subscriptions = (
        await db.scalars(select(Subscription).where(Subscription.status == "active"))
    ).all()
    assert len(subscriptions) == 1
    subscription_id = subscriptions[0].id

    # A second purchase extends the paid period rather than shortening it.
    paid = await _create_paid_order(client, "plus")
    assert paid["plan_code"] == "plus"
    db.expire_all()
    refreshed = await db.get(Subscription, subscription_id)
    assert refreshed is not None
    assert refreshed.current_period_end is not None
    assert refreshed.current_period_end > utcnow()


async def test_upgrade_credits_unused_days_and_keeps_one_subscription(
    client: AsyncClient, db
) -> None:
    await register(client, "upgrade@example.com")
    await _plan(db, code="plus", price=39900)
    await _plan(db, code="premium", price=99900)

    first = await _create_paid_order(client, "plus")
    assert first["amount_kopecks"] == 39900

    created = await client.post("/api/v1/billing/orders", json={"plan_code": "premium"})
    assert created.status_code == 201, created.text
    upgrade = created.json()
    # 30 unused Plus days at 1330 kopecks/day = 39900 credit, capped so that
    # at least 1 kopeck is actually charged.
    assert upgrade["amount_kopecks"] == 60000
    confirmed = await client.post(f"/api/v1/billing/orders/{upgrade['public_id']}/demo-confirm")
    assert confirmed.status_code == 200, confirmed.text

    current = await client.get("/api/v1/billing/subscription")
    assert current.json()["plan_code"] == "premium"
    db.expire_all()
    subscriptions = (await db.scalars(select(Subscription))).all()
    assert len(subscriptions) == 1
    end = subscriptions[0].current_period_end
    assert end is not None
    assert 59 <= (end - utcnow()).days <= 60


async def test_months_multiplier_and_eligibility(client: AsyncClient, db) -> None:
    await register(client, "months@example.com")
    await _plan(db, code="plus", price=39900)
    await _plan(db, code="premium", price=99900)

    created = await client.post("/api/v1/billing/orders", json={"plan_code": "plus", "months": 3})
    assert created.status_code == 201, created.text
    assert created.json()["amount_kopecks"] == 119700
    confirmed = await client.post(
        f"/api/v1/billing/orders/{created.json()['public_id']}/demo-confirm"
    )
    assert confirmed.status_code == 200, confirmed.text

    current = await client.get("/api/v1/billing/subscription")
    assert current.json()["plan_code"] == "plus"
    db.expire_all()
    sub = (await db.scalars(select(Subscription).where(Subscription.status == "active"))).first()
    assert sub is not None and sub.current_period_end is not None
    assert 89 <= (sub.current_period_end - utcnow()).days <= 90

    same = await client.post("/api/v1/billing/preview", json={"plan_code": "plus"})
    assert same.status_code == 200, same.text
    assert same.json()["can_buy"] is False
    lower = await client.post("/api/v1/billing/preview", json={"plan_code": "premium", "months": 3})
    assert lower.json()["can_buy"] is True
    assert lower.json()["total_days"] > 90


async def test_webhook_signature_amount_and_order_ownership(client: AsyncClient, db) -> None:
    await register(client, "webhook@example.com")
    await _plan(db)
    created = await client.post("/api/v1/billing/orders", json={"plan_code": "plus"})
    order = created.json()
    order_id = UUID(order["public_id"])

    db.expire_all()
    stored = await db.get(PaymentOrder, order_id)
    assert stored is not None
    assert stored.provider_payment_id is not None
    payment_id = stored.provider_payment_id
    amount_kopecks = stored.amount_kopecks
    currency = stored.currency
    provider = FakePaymentProvider()

    bad_headers, bad_body = provider.signed_success_webhook(
        order_id=order_id,
        provider_payment_id=payment_id,
        amount_kopecks=amount_kopecks,
        currency=currency,
    )
    bad_headers["X-Fake-Signature"] = "00" * 32
    bad = await client.post("/api/v1/billing/webhooks/fake", content=bad_body, headers=bad_headers)
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_signature"

    # Amount mismatch is recorded under the provider event id, so use a second
    # order to prove validation without poisoning the valid first event.
    await _plan(db, code="premium", price=99900)
    other_order = (
        await client.post("/api/v1/billing/orders", json={"plan_code": "premium"})
    ).json()
    db.expire_all()
    stored_other = await db.get(PaymentOrder, UUID(other_order["public_id"]))
    assert stored_other is not None
    assert stored_other.provider_payment_id is not None
    mismatch_headers, mismatch_body = provider.signed_success_webhook(
        order_id=stored_other.id,
        provider_payment_id=stored_other.provider_payment_id,
        amount_kopecks=1,
        currency=stored_other.currency,
    )
    mismatch = await client.post(
        "/api/v1/billing/webhooks/fake", content=mismatch_body, headers=mismatch_headers
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "amount_mismatch"

    async with extra_client() as other:
        await register(other, "intruder@example.com")
        foreign = await other.get(f"/api/v1/billing/orders/{order['public_id']}")
        assert foreign.status_code == 404
        assert foreign.json()["error"]["code"] == "order_not_found"

    # A valid, correctly priced event succeeds.
    headers, body = provider.signed_success_webhook(
        order_id=order_id,
        provider_payment_id=payment_id,
        amount_kopecks=amount_kopecks,
        currency=currency,
    )
    ok = await client.post("/api/v1/billing/webhooks/fake", content=body, headers=headers)
    assert ok.status_code == 200, ok.text
    assert ok.json()["result"] == "paid"

    duplicate = await client.post("/api/v1/billing/webhooks/fake", content=body, headers=headers)
    assert duplicate.status_code == 200
    assert duplicate.json()["result"] == "duplicate"

    refund_headers, refund_body = provider.signed_refund_webhook(
        order_id=order_id,
        provider_payment_id=payment_id,
        amount_kopecks=amount_kopecks,
        currency=currency,
    )
    refunded = await client.post(
        "/api/v1/billing/webhooks/fake", content=refund_body, headers=refund_headers
    )
    assert refunded.status_code == 200, refunded.text
    assert refunded.json()["result"] == "refunded"

    current = await client.get("/api/v1/billing/subscription")
    assert current.json()["status"] in {"expired", "canceled"}
    assert current.json()["entitlements"] == []


async def test_payments_unavailable_and_plan_validation(
    client: AsyncClient, db, monkeypatch
) -> None:
    await register(client, "blocked@example.com")
    await _plan(db)
    monkeypatch.setattr(settings, "payment_provider", "yookassa")
    monkeypatch.setattr(settings, "yookassa_shop_id", "")
    monkeypatch.setattr(settings, "yookassa_secret_key", "")

    response = await client.post("/api/v1/billing/orders", json={"plan_code": "plus"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "payments_unavailable"

    view = await client.get("/api/v1/billing/subscription")
    assert view.json()["payments_available"] is False
    assert view.json()["payments_demo"] is False

    unknown = await client.post("/api/v1/billing/orders", json={"plan_code": "missing"})
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "payments_unavailable"

    monkeypatch.setattr(settings, "payment_provider", "fake")
    missing = await client.post("/api/v1/billing/orders", json={"plan_code": "missing"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "plan_not_found"


async def test_admin_confirm_crypto_order(client: AsyncClient, db) -> None:
    user_body = await register(client, "crypto-admin@example.com")
    plan = await _plan(db)
    user = await db.scalar(select(User).where(User.public_id == UUID(user_body["public_id"])))
    assert user is not None
    order = PaymentOrder(
        id=uuid4(),
        user_id=user.id,
        plan_id=plan.id,
        provider="crypto",
        status="pending",
        amount_kopecks=plan.price_kopecks,
        currency="RUB",
        idempotency_key="crypto:test",
        expires_at=utcnow() + timedelta(minutes=30),
        raw_metadata={"plan_code": plan.code},
    )
    db.add(order)
    await db.commit()

    setup = await client.post("/api/v1/auth/mfa/setup")
    secret = setup.json()["secret"]
    mfa_confirm = await client.post(
        "/api/v1/auth/mfa/confirm", json={"code": pyotp.TOTP(secret).now()}
    )
    if mfa_confirm.status_code == 200 and mfa_confirm.json().get("csrf_token"):
        client.headers["X-CSRF-Token"] = mfa_confirm.json()["csrf_token"]
    me = await client.get("/api/v1/auth/me")
    await _set_role(db, me.json()["user"]["public_id"], "superadmin")

    confirmed = await client.post(f"/api/v1/admin/payments/{order.id}/confirm")
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["order"]["status"] == "paid"
    again = await client.post(f"/api/v1/admin/payments/{order.id}/confirm")
    assert again.status_code == 200
    current = await client.get("/api/v1/billing/subscription")
    assert current.json()["status"] == "active"


async def test_admin_payment_detail_refund_grant_and_reconcile(client: AsyncClient, db) -> None:
    await register(client, "admin-pay@example.com")
    plan = await _plan(db)
    plan_id = plan.id
    paid = await _create_paid_order(client, "plus")

    setup = await client.post("/api/v1/auth/mfa/setup")
    secret = setup.json()["secret"]
    confirmed = await client.post(
        "/api/v1/auth/mfa/confirm", json={"code": pyotp.TOTP(secret).now()}
    )
    assert confirmed.status_code == 200
    client.headers["X-CSRF-Token"] = confirmed.json()["csrf_token"]
    me = await client.get("/api/v1/auth/me")
    await _set_role(db, me.json()["user"]["public_id"], "superadmin")

    detail = await client.get(f"/api/v1/admin/payments/{paid['public_id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["order"]["status"] == "paid"
    assert len(detail.json()["events"]) == 1
    assert detail.json()["events"][0]["signature_valid"] is True

    reconcile = await client.get("/api/v1/admin/payments-reconcile")
    assert reconcile.status_code == 200, reconcile.text
    assert reconcile.json()["paid_orders"] == 1
    assert reconcile.json()["active_subscriptions"] == 1
    assert reconcile.json()["paid_without_subscription"] == 0

    refund = await client.post(
        f"/api/v1/admin/payments/{paid['public_id']}/refund",
        json={"reason": "Проверка возврата в тесте"},
    )
    assert refund.status_code == 200, refund.text
    assert refund.json()["order"]["status"] == "refunded"

    current = await client.get("/api/v1/billing/subscription")
    assert current.json()["status"] in {"expired", "canceled"}
    db.expire_all()
    subscription = await db.scalar(select(Subscription).where(Subscription.plan_id == plan_id))
    assert subscription is not None
    assert subscription.status == "canceled"

    admin_public_id = me.json()["user"]["public_id"]

    grant = await client.post(
        f"/api/v1/admin/users/{admin_public_id}/entitlements",
        json={"code": "see_who_liked", "days": 10},
    )
    assert grant.status_code == 200, grant.text
    assert grant.json()["code"] == "see_who_liked"
    assert grant.json()["expires_at"] is not None

    invalid = await client.post(
        f"/api/v1/admin/users/{admin_public_id}/entitlements",
        json={"code": "not_a_real_entitlement", "days": 10},
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "unknown_entitlement"

    revoke = await client.delete(
        f"/api/v1/admin/users/{admin_public_id}/entitlements/see_who_liked"
    )
    assert revoke.status_code == 200
    assert revoke.json()["ok"] is True

    missing = await client.delete(
        f"/api/v1/admin/users/{admin_public_id}/entitlements/see_who_liked"
    )
    assert missing.status_code == 404


@pytest.mark.parametrize("command", ["refund"])
async def test_demo_confirm_requires_fake_mode_and_ownership(
    client: AsyncClient, db, monkeypatch, command: str
) -> None:
    del command
    await register(client, "demo-mode@example.com")
    await _plan(db)
    created = await client.post("/api/v1/billing/orders", json={"plan_code": "plus"})
    order = created.json()

    async with extra_client() as other:
        await register(other, "demo-other@example.com")
        foreign = await other.post(f"/api/v1/billing/orders/{order['public_id']}/demo-confirm")
        assert foreign.status_code == 404

    monkeypatch.setattr(settings, "payment_provider", "yookassa")
    monkeypatch.setattr(settings, "yookassa_shop_id", "shop")
    monkeypatch.setattr(settings, "yookassa_secret_key", "secret")
    denied = await client.post(f"/api/v1/billing/orders/{order['public_id']}/demo-confirm")
    assert denied.status_code == 404
    assert denied.json()["error"]["code"] == "demo_payment_unavailable"


async def _stars_account(db, *, telegram_id: str) -> User:
    from zooffer.db.models import AuthIdentity

    user = User(id=uuid4(), public_id=uuid4(), status="active")
    db.add(user)
    await db.flush()
    db.add(AuthIdentity(provider="telegram", provider_user_id=telegram_id, user_id=user.id))
    await db.commit()
    return user


async def test_stars_owner_transaction_replay_and_charge_validation(db, monkeypatch) -> None:
    from zooffer.core.errors import ValidationAppError
    from zooffer.services import billing_service as billing

    monkeypatch.setattr(settings, "telegram_stars_enabled", True)
    buyer = await _stars_account(db, telegram_id="9001001")
    stranger = await _stars_account(db, telegram_id="9001002")
    plan = await _plan(db)
    plan.stars_amount = 149
    await db.commit()
    order, _ = await billing.prepare_stars_order(db, buyer, plan.code)
    payload = billing.stars_invoice_payload(order)
    assert order.stars_amount == 149
    other, _ = await billing.prepare_stars_order(db, stranger, plan.code)
    other_payload = billing.stars_invoice_payload(other)
    with pytest.raises(ValidationAppError, match="другому"):
        await billing.validate_stars_precheckout(
            db, payload=payload, total_amount=149, telegram_user_id=9001002, query_id="forged"
        )
    await db.rollback()
    with pytest.raises(ValidationAppError, match="Сумма"):
        await billing.validate_stars_precheckout(
            db, payload=payload, total_amount=1, telegram_user_id=9001001, query_id="amount"
        )
    await db.rollback()
    with pytest.raises(ValidationAppError, match="валюта"):
        await billing.validate_stars_precheckout(
            db,
            payload=payload,
            total_amount=149,
            telegram_user_id=9001001,
            query_id="currency",
            currency="RUB",
        )
    await db.rollback()
    await billing.validate_stars_precheckout(
        db, payload=payload, total_amount=149, telegram_user_id=9001001, query_id="query-1"
    )
    await billing.validate_stars_precheckout(
        db, payload=payload, total_amount=149, telegram_user_id=9001001, query_id="query-1"
    )
    with pytest.raises(ValidationAppError, match="уже начата"):
        await billing.validate_stars_precheckout(
            db, payload=payload, total_amount=149, telegram_user_id=9001001, query_id="query-2"
        )
    await db.rollback()
    await billing.validate_stars_precheckout(
        db, payload=other_payload, total_amount=149, telegram_user_id=9001002, query_id="query-3"
    )
    confirmed = await billing.confirm_stars_payment(
        db, payload=payload, charge_id="test-charge-id", telegram_user_id=9001001, total_amount=149
    )
    assert confirmed.status == "paid"
    period_end = await db.scalar(
        select(Subscription.current_period_end).where(Subscription.user_id == confirmed.user_id)
    )
    await billing.confirm_stars_payment(
        db, payload=payload, charge_id="test-charge-id", telegram_user_id=9001001, total_amount=149
    )
    assert period_end == await db.scalar(
        select(Subscription.current_period_end).where(Subscription.user_id == confirmed.user_id)
    )
    with pytest.raises(ValidationAppError, match="другому"):
        await billing.confirm_stars_payment(
            db,
            payload=payload,
            charge_id="test-charge-id",
            telegram_user_id=9001002,
            total_amount=149,
        )
    await db.rollback()
    with pytest.raises(ValidationAppError, match="уже использован"):
        await billing.confirm_stars_payment(
            db,
            payload=other_payload,
            charge_id="test-charge-id",
            telegram_user_id=9001002,
            total_amount=149,
        )
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(Subscription)) == 1
    assert await db.scalar(select(func.count()).select_from(PaymentEvent)) == 1


async def test_stars_concurrent_prepare_and_settlement(db, engine, monkeypatch) -> None:
    import asyncio

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from zooffer.services import billing_service as billing

    monkeypatch.setattr(settings, "telegram_stars_enabled", True)
    buyer = await _stars_account(db, telegram_id="9002001")
    plan = await _plan(db)
    plan.stars_amount = 149
    await db.commit()
    buyer_id, plan_code = buyer.id, plan.code
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def create() -> str:
        async with factory() as session:
            user = await session.get(User, buyer_id)
            assert user is not None
            order, _ = await billing.prepare_stars_order(session, user, plan_code)
            return billing.stars_invoice_payload(order)

    payloads = await asyncio.gather(*(create() for _ in range(8)))
    assert len(set(payloads)) == 1
    payload = payloads[0]
    await billing.validate_stars_precheckout(
        db, payload=payload, total_amount=149, telegram_user_id=9002001, query_id="query"
    )

    async def settle() -> None:
        async with factory() as session:
            await billing.confirm_stars_payment(
                session,
                payload=payload,
                charge_id="race-charge",
                telegram_user_id=9002001,
                total_amount=149,
            )

    await asyncio.gather(*(settle() for _ in range(8)))
    assert await db.scalar(select(func.count()).select_from(PaymentOrder)) == 1
    assert await db.scalar(select(func.count()).select_from(PaymentEvent)) == 1
    assert await db.scalar(select(func.count()).select_from(Subscription)) == 1
    sub = await db.scalar(select(Subscription))
    assert sub is not None and sub.current_period_end and sub.current_period_start
    assert (sub.current_period_end - sub.current_period_start).days == 30


async def test_stars_refund_preserves_other_paid_renewal(db, monkeypatch) -> None:
    from zooffer.services import billing_service as billing

    monkeypatch.setattr(settings, "telegram_stars_enabled", True)
    buyer = await _stars_account(db, telegram_id="9003001")
    plan = await _plan(db)
    plan.stars_amount = 149
    await db.commit()
    paid_ids = []
    for number in (1, 2):
        order, _ = await billing.prepare_stars_order(db, buyer, plan.code)
        payload = billing.stars_invoice_payload(order)
        await billing.validate_stars_precheckout(
            db,
            payload=payload,
            total_amount=149,
            telegram_user_id=9003001,
            query_id=f"query-{number}",
        )
        await billing.confirm_stars_payment(
            db,
            payload=payload,
            charge_id=f"refund-test-{number}",
            telegram_user_id=9003001,
            total_amount=149,
        )
        paid_ids.append(order.id)
    sub = await db.scalar(select(Subscription))
    assert sub is not None and sub.current_period_end is not None
    assert sub.current_period_end > utcnow() + timedelta(days=59)
    await billing.confirm_stars_refund(
        db,
        payload=f"stars:{paid_ids[0]}",
        charge_id="refund-test-1",
        total_amount=149,
        currency="XTR",
    )
    assert sub.status == "active"
    assert 29 <= (sub.current_period_end - utcnow()).days <= 30
    before = sub.current_period_end
    await billing.confirm_stars_refund(
        db,
        payload=f"stars:{paid_ids[0]}",
        charge_id="refund-test-1",
        total_amount=149,
        currency="XTR",
    )
    assert sub.current_period_end == before
    totals = await billing.reconcile(db)
    assert totals["refunded_stars"] == 149
    assert totals["refunded_kopecks"] == 0


async def test_stars_provider_invoice_and_refund_mock_transport() -> None:
    import json

    import httpx

    from zooffer.services.payments import TelegramStarsProvider

    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append((request.url.path.rsplit("/", 1)[-1], body))
        if request.url.path.endswith("/createInvoiceLink"):
            return httpx.Response(200, json={"ok": True, "result": "https://t.me/$fixture"})
        if request.url.path.endswith("/refundStarPayment"):
            return httpx.Response(200, json={"ok": True, "result": True})
        raise AssertionError("Unexpected outbound method")

    provider = TelegramStarsProvider(
        bot_token="123456:TEST_TOKEN_FOR_UNIT_TESTS_ONLY",
        transport=httpx.MockTransport(respond),
    )
    link = await provider.create_invoice_link(
        title="Zooffer", description="Synthetic test", payload="stars:fixture", stars_amount=149
    )
    assert link == "https://t.me/$fixture"
    assert requests[0][1]["currency"] == "XTR"
    assert requests[0][1]["provider_token"] == ""
    assert requests[0][1]["prices"] == [{"label": "Zooffer", "amount": 149}]
    assert "subscription_period" not in requests[0][1]
    result = await provider.refund(
        "mock-charge-id", 149, "reviewed-refund", metadata={"telegram_user_id": 123456}
    )
    assert result == "stars-refund-mock-charge-id"
    assert requests[1] == (
        "refundStarPayment",
        {
            "user_id": 123456,
            "telegram_payment_charge_id": "mock-charge-id",
        },
    )


async def test_unmatched_stars_review_refund_pending_retry_and_receipt(db, monkeypatch) -> None:
    from zooffer.core.errors import ValidationAppError
    from zooffer.services import billing_service as billing
    from zooffer.services.payments import PaymentProviderError

    actor = User(id=uuid4(), public_id=uuid4(), role="superadmin", status="active")
    db.add(actor)
    await db.commit()
    actor_id = actor.id
    await billing.record_stars_receipt_for_review(
        db,
        payload="stars:unknown",
        charge_id="unmatched-authentic-charge",
        telegram_user_id=900011,
        total_amount=149,
        currency="XTR",
        reason="stars_order_not_found",
    )
    reviews = await billing.stars_reviews(db, status="open", limit=10)
    assert len(reviews) == 1 and reviews[0]["can_refund"]
    assert "telegram_user_id" not in reviews[0]
    event_id = UUID(reviews[0]["event_id"])
    calls = []

    class MockFailingProvider:
        async def refund(self, charge, amount, key, metadata=None):
            calls.append((charge, amount, metadata))
            raise PaymentProviderError(
                "Synthetic uncertain network error", code="stars_refund_failed"
            )

    monkeypatch.setattr(billing, "get_payment_provider", lambda name=None: MockFailingProvider())
    with pytest.raises(PaymentProviderError):
        await billing.refund_unmatched_stars_receipt(db, actor, event_id, reason="Fixture refund")
    assert len(calls) == 1
    assert calls[0] == ("unmatched-authentic-charge", 149, {"telegram_user_id": 900011})
    pending = await billing.stars_reviews(db, status="open", limit=10)
    assert pending[0]["refund_state"] == "pending" and not pending[0]["can_refund"]
    with pytest.raises(ValidationAppError):
        await billing.refund_unmatched_stars_receipt(db, actor, event_id, reason="Retry forbidden")
    await db.rollback()
    assert len(calls) == 1
    # A wrong refund receipt cannot close the pending review.
    with pytest.raises(ValidationAppError):
        await billing.complete_unmatched_stars_refund(
            db, charge_id="unmatched-authentic-charge", total_amount=1, currency="XTR"
        )
    await db.rollback()
    import httpx

    from zooffer.services.payments import TelegramStarsProvider

    visible = False

    def history(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/getStarTransactions")
        transactions = (
            [
                {
                    "id": "unmatched-authentic-charge",
                    "amount": 149,
                    "receiver": {"type": "user", "user": {"id": 900011}},
                }
            ]
            if visible
            else []
        )
        return httpx.Response(200, json={"ok": True, "result": {"transactions": transactions}})

    adapter = TelegramStarsProvider(
        bot_token="123456:TEST_TOKEN_FOR_UNIT_TESTS_ONLY",
        transport=httpx.MockTransport(history),
    )
    monkeypatch.setattr(billing, "get_payment_provider", lambda name=None: adapter)
    actor = await db.get(User, actor_id)
    assert actor is not None
    with pytest.raises(ValidationAppError) as inconclusive:
        await billing.reconcile_unmatched_stars_refund(db, actor, event_id)
    assert inconclusive.value.code == "stars_refund_inconclusive"
    pending = await billing.stars_reviews(db, status="open", limit=10)
    assert pending[0]["refund_state"] == "pending"
    visible = True
    complete = await billing.reconcile_unmatched_stars_refund(db, actor, event_id)
    assert complete and complete["refund_state"] == "succeeded"
    duplicate = await billing.complete_unmatched_stars_refund(
        db, charge_id="unmatched-authentic-charge", total_amount=149, currency="XTR"
    )
    assert duplicate and duplicate["refund_state"] == "succeeded"
    assert await billing.stars_reviews(db, status="open", limit=10) == []
    assert len(await billing.stars_reviews(db, status="resolved", limit=10)) == 1
    assert await db.scalar(select(func.count()).select_from(Subscription)) == 0


async def test_unmatched_refund_cannot_intercept_legitimate_stars_payment(db, monkeypatch) -> None:
    from zooffer.core.errors import ValidationAppError
    from zooffer.services import billing_service as billing

    monkeypatch.setattr(settings, "telegram_stars_enabled", True)
    buyer = await _stars_account(db, telegram_id="990001")
    buyer.role = "superadmin"
    buyer_id = buyer.id
    plan = await _plan(db)
    plan.stars_amount = 149
    await db.commit()
    order, _ = await billing.prepare_stars_order(db, buyer, plan.code)
    payload = billing.stars_invoice_payload(order)
    await billing.validate_stars_precheckout(
        db,
        payload=payload,
        total_amount=149,
        telegram_user_id=990001,
        query_id="query-intercept",
    )
    await billing.record_stars_receipt_for_review(
        db,
        payload=payload,
        charge_id="valid-charge-with-review",
        telegram_user_id=990001,
        total_amount=149,
        currency="XTR",
        reason="synthetic-review",
    )
    event_id = UUID((await billing.stars_reviews(db, status="open", limit=10))[0]["event_id"])
    await billing.confirm_stars_payment(
        db,
        payload=payload,
        charge_id="valid-charge-with-review",
        telegram_user_id=990001,
        total_amount=149,
    )
    view = (await billing.stars_reviews(db, status="open", limit=10))[0]
    assert view["can_resolve"] and not view["can_refund"]
    with pytest.raises(ValidationAppError):
        await billing.refund_unmatched_stars_receipt(db, buyer, event_id, reason="Forbidden")
    await db.rollback()
    # Re-load actor after rollback to avoid async expired ORM attributes.
    actor = await db.scalar(select(User).where(User.id == buyer_id))
    assert actor is not None
    resolved = await billing.resolve_stars_review(db, actor, event_id, reason="Order accounted")
    assert resolved["refund_state"] == "matched"
    assert await db.scalar(select(func.count()).select_from(Subscription)) == 1


async def test_admin_stars_review_permissions_and_mock_refund(client, db, monkeypatch) -> None:
    from zooffer.services import billing_service as billing

    await register(client, "review-admin@example.com")
    me = (await client.get("/api/v1/auth/me")).json()["user"]
    assert (await client.get("/api/v1/admin/stars-reviews")).status_code == 403
    await _set_role(db, me["public_id"], "admin")
    assert (await client.get("/api/v1/admin/stars-reviews")).status_code == 403
    setup = await client.post("/api/v1/auth/mfa/setup")
    confirm = await client.post(
        "/api/v1/auth/mfa/confirm", json={"code": pyotp.TOTP(setup.json()["secret"]).now()}
    )
    assert confirm.status_code == 200, confirm.text
    client.headers["X-CSRF-Token"] = confirm.json()["csrf_token"]
    await billing.record_stars_receipt_for_review(
        db,
        payload="stars:orphan-fixture",
        charge_id="orphan-api-fixture",
        telegram_user_id=900123,
        total_amount=149,
        currency="XTR",
        reason="stars_order_not_found",
    )
    listing = await client.get("/api/v1/admin/stars-reviews")
    assert listing.status_code == 200, listing.text
    item = listing.json()["items"][0]
    assert item["can_refund"] and "telegram_user_id" not in item
    url = f"/api/v1/admin/stars-reviews/{item['event_id']}/refund"
    denied = await client.post(url, json={"reason": "Synthetic test"})
    assert denied.status_code == 403
    await _set_role(db, me["public_id"], "superadmin")
    calls = []

    class MockProvider:
        async def refund(self, charge, amount, key, metadata=None):
            calls.append((charge, amount, metadata))
            return "mock-provider-refund"

    monkeypatch.setattr(billing, "get_payment_provider", lambda name=None: MockProvider())
    done = await client.post(url, json={"reason": "Synthetic refund"})
    assert done.status_code == 200, done.text
    assert done.json()["refund_state"] == "succeeded"
    assert not done.json()["can_refund"]
    assert calls == [("orphan-api-fixture", 149, {"telegram_user_id": 900123})]
    again = await client.post(url, json={"reason": "Duplicate denied"})
    assert again.status_code == 422
    assert len(calls) == 1
    verified = await client.get("/api/v1/admin/stars-reviews?status=resolved")
    assert verified.json()["items"][0]["refund_state"] == "succeeded"
    reconcile = await client.get("/api/v1/admin/payments-reconcile")
    assert reconcile.json()["unmatched_refunded_stars"] == 149


async def test_pending_review_refund_blocks_late_stars_entitlement(db, monkeypatch) -> None:
    from zooffer.core.errors import ValidationAppError
    from zooffer.services import billing_service as billing
    from zooffer.services.payments import PaymentProviderError

    monkeypatch.setattr(settings, "telegram_stars_enabled", True)
    buyer = await _stars_account(db, telegram_id="991001")
    plan = await _plan(db)
    plan.stars_amount = 149
    buyer.role = "superadmin"
    await db.commit()
    order, _ = await billing.prepare_stars_order(db, buyer, plan.code)
    payload = billing.stars_invoice_payload(order)
    await billing.validate_stars_precheckout(
        db,
        payload=payload,
        total_amount=149,
        telegram_user_id=991001,
        query_id="late-query",
    )
    await billing.record_stars_receipt_for_review(
        db,
        payload=payload,
        charge_id="late-fixture",
        telegram_user_id=991001,
        total_amount=149,
        currency="XTR",
        reason="synthetic-delayed-receipt",
    )
    event_id = UUID((await billing.stars_reviews(db, status="open", limit=10))[0]["event_id"])

    class MockProvider:
        async def refund(self, *args, **kwargs):
            raise PaymentProviderError("Uncertain response", code="stars_refund_failed")

    monkeypatch.setattr(billing, "get_payment_provider", lambda name=None: MockProvider())
    with pytest.raises(PaymentProviderError):
        await billing.refund_unmatched_stars_receipt(
            db, buyer, event_id, reason="Synthetic pending"
        )
    with pytest.raises(ValidationAppError) as blocked:
        await billing.confirm_stars_payment(
            db,
            payload=payload,
            charge_id="late-fixture",
            telegram_user_id=991001,
            total_amount=149,
        )
    assert blocked.value.code == "stars_refund_in_progress"
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(Subscription)) == 0


async def test_stars_waits_for_existing_legacy_paid_period(db, monkeypatch):
    from zooffer.core.errors import ValidationAppError
    from zooffer.services import billing_service as billing

    monkeypatch.setattr(settings, "telegram_stars_enabled", True)
    buyer = await _stars_account(db, telegram_id="991002")
    plan = await _plan(db)
    plan.stars_amount = 149
    db.add(
        Subscription(
            id=uuid4(),
            user_id=buyer.id,
            plan_id=plan.id,
            provider="fake",
            status="active",
            current_period_start=utcnow(),
            current_period_end=utcnow() + timedelta(days=15),
        )
    )
    await db.commit()
    with pytest.raises(ValidationAppError) as blocked:
        await billing.prepare_stars_order(db, buyer, plan.code)
    assert blocked.value.code == "stars_legacy_period_active"
    await db.rollback()
    assert await db.scalar(select(func.count()).select_from(PaymentOrder)) == 0


async def test_normal_stars_refund_uncertain_response_blocks_retry(db, monkeypatch) -> None:
    from zooffer.core.errors import ValidationAppError
    from zooffer.services import billing_service as billing
    from zooffer.services.payments import PaymentProviderError

    monkeypatch.setattr(settings, "telegram_stars_enabled", True)
    buyer = await _stars_account(db, telegram_id="992001")
    buyer.role = "superadmin"
    plan = await _plan(db)
    plan.stars_amount = 149
    await db.commit()
    order, _ = await billing.prepare_stars_order(db, buyer, plan.code)
    payload = billing.stars_invoice_payload(order)
    order_id = order.id
    buyer_id = buyer.id
    await billing.validate_stars_precheckout(
        db,
        payload=payload,
        total_amount=149,
        telegram_user_id=992001,
        query_id="normal-refund",
    )
    await billing.confirm_stars_payment(
        db,
        payload=payload,
        charge_id="normal-refund-fixture",
        telegram_user_id=992001,
        total_amount=149,
    )
    calls = []

    class MockProvider:
        async def refund(self, charge, amount, key, metadata=None):
            calls.append(charge)
            raise PaymentProviderError("Uncertain response", code="stars_refund_failed")

    monkeypatch.setattr(billing, "get_payment_provider", lambda name=None: MockProvider())
    with pytest.raises(PaymentProviderError):
        await billing.admin_refund(db, buyer, order_id, reason="Synthetic refund")
    detail = await billing.admin_payment_detail(db, order_id)
    assert detail.refund_status == "pending" and not detail.can_refund
    with pytest.raises(ValidationAppError):
        await billing.admin_refund(db, buyer, order_id, reason="Duplicate denied")
    await db.rollback()
    assert calls == ["normal-refund-fixture"]
    import httpx

    from zooffer.services.payments import TelegramStarsProvider

    def provider_history(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/getStarTransactions")
        return httpx.Response(
            200,
            json={
                "ok": True,
                "result": {
                    "transactions": [
                        {
                            "id": "normal-refund-fixture",
                            "amount": 149,
                            "receiver": {"type": "user", "user": {"id": 992001}},
                        }
                    ]
                },
            },
        )

    real_adapter = TelegramStarsProvider(
        bot_token="123456:TEST_TOKEN_FOR_UNIT_TESTS_ONLY",
        transport=httpx.MockTransport(provider_history),
    )
    monkeypatch.setattr(billing, "get_payment_provider", lambda name=None: real_adapter)
    buyer = await db.get(User, buyer_id)
    assert buyer is not None
    await billing.reconcile_normal_stars_refund(db, buyer, order_id)
    detail = await billing.admin_payment_detail(db, order_id)
    assert detail.order.status == "refunded" and detail.refund_status == "succeeded"


async def test_stars_reconciliation_only_matches_exact_outgoing_transaction() -> None:
    import json

    import httpx

    from zooffer.services.payments import TelegramStarsProvider

    calls = []
    outgoing = {
        "id": "charge",
        "amount": 149,
        "receiver": {"type": "user", "user": {"id": 12345}},
    }

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/getStarTransactions")
        calls.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "ok": True,
                "result": {
                    "transactions": [
                        {
                            "id": "charge",
                            "amount": 149,
                            "source": {"type": "user", "user": {"id": 12345}},
                        },
                        {"id": "charge", "amount": 1, "receiver": outgoing["receiver"]},
                        {
                            "id": "charge",
                            "amount": 149,
                            "receiver": {"type": "user", "user": {"id": 6}},
                        },
                        outgoing,
                    ]
                },
            },
        )

    provider = TelegramStarsProvider(
        bot_token="123456:TEST_TOKEN_FOR_UNIT_TESTS_ONLY", transport=httpx.MockTransport(respond)
    )
    assert await provider.find_refund(charge_id="charge", payer_id=12345, stars_amount=149)
    assert not await provider.find_refund(charge_id="different", payer_id=12345, stars_amount=149)
    assert calls == [{"offset": 0, "limit": 100}, {"offset": 0, "limit": 100}]
