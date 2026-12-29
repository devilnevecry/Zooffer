"""No provider contact: synthetic Telegram IDs and mock API."""

import os
import uuid
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# These defaults are solely for isolated test imports and don't use the app engine below.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
from app import billing
from app.auth import User, AuthSession, digest, current_user
from app.db import Base, get_db


@pytest.fixture
def client(monkeypatch):
    fixture_url = os.getenv("BILLING_TEST_DATABASE_URL")
    schema = None
    root_engine = None
    if fixture_url:
        schema = "billing_test_" + uuid.uuid4().hex
        root_engine = create_engine(fixture_url)
        with root_engine.begin() as conn:
            conn.execute(text(f"CREATE SCHEMA {schema}"))
        engine = create_engine(
            fixture_url, connect_args={"options": "-c search_path=" + schema}
        )
    else:
        engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    tables = [
        User.__table__,
        AuthSession.__table__,
        billing.Order.__table__,
        billing.Receipt.__table__,
        billing.BotDelivery.__table__,
        billing.SearchPreset.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    session = sessionmaker(bind=engine, expire_on_commit=False)
    with session() as db:
        db.add_all(
            [
                User(id=1, name="Owner", city="Test", telegram_id=123456, role="user"),
                User(id=2, name="Admin", city="Test", telegram_id=234567, role="admin"),
                User(id=3, name="Email", city="Test", role="user"),
            ]
        )
        db.flush()
        db.add(
            AuthSession(
                digest=digest("fixture-admin"),
                user_id=2,
                expires_at=billing.now() + timedelta(hours=1),
                mfa_until=billing.now() + timedelta(minutes=10),
            )
        )
        db.commit()
    active = {"id": 1}
    calls = []
    fail = {"refund": False}

    def provider(method, data):
        calls.append((method, data))
        if method == "refundStarPayment" and fail["refund"]:
            from fastapi import HTTPException

            raise HTTPException(502, "Unknown result")
        return "https://t.me/$fixture" if method == "createInvoiceLink" else True

    def db_override():
        with session() as db:
            yield db

    def user_override():
        with session() as db:
            return db.get(User, active["id"])

    app = FastAPI()
    app.include_router(billing.router)
    app.include_router(billing.bot_router)
    app.dependency_overrides[get_db] = db_override
    app.dependency_overrides[current_user] = user_override
    for key, value in {
        "TELEGRAM_STARS_ENABLED": "true",
        "TELEGRAM_BOT_TOKEN": "synthetic",
        "TELEGRAM_WEBHOOK_SECRET": "fixture-secret-1234567890",
        "STARS_PLUS_XTR": "149",
        "SUPPORT_URL": "https://example.test/support",
        "APP_URL": "https://example.test",
        "TELEGRAM_BOT_ENABLED": "false",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(billing, "telegram", provider)
    with TestClient(app) as c:
        c.headers["Authorization"] = "Bearer fixture-admin"
        yield c, session, active, calls, fail
    engine.dispose()
    if schema and root_engine:
        with root_engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        root_engine.dispose()


HEADER = {"X-Telegram-Bot-Api-Secret-Token": "fixture-secret-1234567890"}


def order(client):
    c, s, _, calls, _ = client
    response = c.post("/api/billing/invoice", json={"plan_code": "plus"})
    assert response.status_code == 200, response.text
    return response.json()["order_id"], calls[-1][1]["payload"]


def pre(c, payload, payer=123456, amount=149, qid="query1"):
    return c.post(
        "/api/telegram/webhook",
        headers=HEADER,
        json={
            "pre_checkout_query": {
                "id": qid,
                "from": {"id": payer},
                "currency": "XTR",
                "total_amount": amount,
                "invoice_payload": payload,
            }
        },
    )


def pay(c, payload, payer=123456, amount=149, charge="charge1"):
    return c.post(
        "/api/telegram/webhook",
        headers=HEADER,
        json={
            "message": {
                "from": {"id": payer},
                "successful_payment": {
                    "currency": "XTR",
                    "total_amount": amount,
                    "invoice_payload": payload,
                    "telegram_payment_charge_id": charge,
                },
            }
        },
    )


def paid(client):
    c = client[0]
    oid, payload = order(client)
    assert pre(c, payload).status_code == 200
    assert pay(c, payload).status_code == 200
    assert c.get("/api/billing/status").json()["active"]
    return oid, payload


def test_disabled(client, monkeypatch):
    c, _, _, calls, _ = client
    monkeypatch.setenv("TELEGRAM_STARS_ENABLED", "false")
    assert not c.get("/api/billing/plans").json()["enabled"]
    assert c.post("/api/billing/invoice", json={"plan_code": "plus"}).status_code == 503
    assert calls == []
    assert c.post("/api/telegram/webhook", json={}).status_code == 403


@pytest.mark.parametrize("payer,amount", [(234567, 149), (123456, 150)])
def test_wrong_precheckout_and_receipt(client, payer, amount):
    c, s, _, calls, _ = client
    oid, payload = order(client)
    assert pre(c, payload, payer, amount).status_code == 200
    assert calls[-1][1]["ok"] is False
    assert pay(c, payload, payer, amount).status_code == 200
    assert not c.get("/api/billing/status").json()["active"]
    with s() as db:
        assert db.get(billing.Receipt, "charge1").state == "unmatched"


def test_linked_only(client):
    c, _, active, calls, _ = client
    active["id"] = 3
    assert c.post("/api/billing/invoice", json={"plan_code": "plus"}).status_code == 409
    assert calls == []


def test_replay_and_single_checkout(client):
    c, s, _, calls, _ = client
    oid, payload = order(client)
    assert c.post("/api/billing/invoice", json={"plan_code": "plus"}).status_code == 409
    assert pre(c, payload).status_code == 200 and calls[-1][1]["ok"] is True
    assert (
        pre(c, payload, qid="other").status_code == 200 and calls[-1][1]["ok"] is False
    )
    assert pay(c, payload).status_code == 200
    initial = c.get("/api/billing/status").json()
    assert (
        initial["active"]
        and initial["premium_badge"]
        and initial["auto_renew"] is False
    )
    assert pay(c, payload).status_code == 200
    assert c.get("/api/billing/status").json() == initial
    assert pay(c, payload, charge="new_duplicate").status_code == 200
    assert c.get("/api/billing/status").json() == initial
    with s() as db:
        assert db.get(billing.Receipt, "new_duplicate").state == "unmatched"


def test_paid_when_disabled(client, monkeypatch):
    c = client[0]
    _, payload = order(client)
    assert pre(c, payload).status_code == 200
    monkeypatch.setenv("TELEGRAM_STARS_ENABLED", "false")
    assert pay(c, payload).status_code == 200
    assert c.get("/api/billing/status").json()["active"]


def test_expiry_and_renewal(client):
    c, s, _, _, _ = client
    oid, _ = paid(client)
    with s() as db:
        o = db.get(billing.Order, oid)
        o.paid_at = billing.now() - timedelta(days=31)
        db.commit()
    assert not c.get("/api/billing/status").json()["active"]
    assert c.get("/api/billing/badge/1").json() == {"premium_badge": False}


def test_refund_permissions_and_replay(client):
    c, s, active, calls, _ = client
    oid, _ = paid(client)
    path = f"/api/billing/admin/orders/{oid}/refund"
    body = {"confirm": True, "reason": "Owner request"}
    assert c.post(path, json=body).status_code == 403
    active["id"] = 2
    assert c.post(path, json={**body, "confirm": False}).status_code == 422
    assert c.post(path, json=body).status_code == 200
    assert c.post(path, json=body).status_code == 409
    assert len([x for x in calls if x[0] == "refundStarPayment"]) == 1
    active["id"] = 1
    assert not c.get("/api/billing/status").json()["active"]


def test_uncertain_refund_no_retry(client):
    c, s, active, calls, fail = client
    oid, payload = paid(client)
    active["id"] = 2
    fail["refund"] = True
    path = f"/api/billing/admin/orders/{oid}/refund"
    body = {"confirm": True, "reason": "Owner request"}
    assert c.post(path, json=body).status_code == 502
    assert c.post(path, json=body).status_code == 409
    assert len([x for x in calls if x[0] == "refundStarPayment"]) == 1
    with s() as db:
        assert db.get(billing.Order, oid).status == "refund_pending"
    assert (
        c.post(
            "/api/telegram/webhook",
            headers=HEADER,
            json={
                "message": {
                    "from": {"id": 123456},
                    "refunded_payment": {
                        "currency": "XTR",
                        "total_amount": 149,
                        "invoice_payload": payload,
                        "telegram_payment_charge_id": "charge1",
                    },
                }
            },
        ).status_code
        == 200
    )
    with s() as db:
        assert db.get(billing.Order, oid).status == "refunded"


def test_bot_opt_in_and_duplicate(client, monkeypatch):
    c, _, _, calls, _ = client
    msg = {
        "update_id": 100,
        "message": {
            "from": {"id": 123456},
            "chat": {"id": 123456, "type": "private"},
            "text": "/start",
        },
    }
    assert c.post("/api/telegram/webhook", headers=HEADER, json=msg).status_code == 200
    assert calls == []
    monkeypatch.setenv("TELEGRAM_BOT_ENABLED", "true")
    assert c.post("/api/telegram/webhook", headers=HEADER, json=msg).status_code == 200
    assert c.post("/api/telegram/webhook", headers=HEADER, json=msg).status_code == 200
    assert len([x for x in calls if x[0] == "sendMessage"]) == 1


def test_presets_limits_and_isolation(client):
    c, s, active, _, _ = client
    path = "/api/billing/presets"
    assert c.get(path).json()["limit"] == 2
    ids = []
    for i in range(2):
        r = c.post(path, json={"name": str(i), "city": "Test", "breed": "Cat"})
        assert r.status_code == 201
        ids.append(r.json()["id"])
    assert c.post(path, json={"name": "third"}).status_code == 409
    active["id"] = 3
    assert c.delete(path + "/" + str(ids[0])).status_code == 404
    assert c.get(path).json()["items"] == []
    active["id"] = 1
    oid, _ = paid(client)
    assert c.get(path).json()["limit"] == 10
    assert c.post(path, json={"name": "third"}).status_code == 201
    with s() as db:
        o = db.get(billing.Order, oid)
        o.paid_at = billing.now() - timedelta(days=31)
        db.commit()
    result = c.get(path).json()
    assert result["limit"] == 2 and len(result["items"]) == 3
    assert c.post(path, json={"name": "fourth"}).status_code == 409
    assert c.delete(path + "/" + str(ids[0])).status_code == 204


def test_refund_out_of_order_never_grants(client):
    c, s, _, _, _ = client
    oid, payload = order(client)
    assert pre(c, payload).status_code == 200
    assert (
        c.post(
            "/api/telegram/webhook",
            headers=HEADER,
            json={
                "message": {
                    "from": {"id": 123456},
                    "refunded_payment": {
                        "currency": "XTR",
                        "total_amount": 149,
                        "invoice_payload": payload,
                        "telegram_payment_charge_id": "charge1",
                    },
                }
            },
        ).status_code
        == 200
    )
    assert pay(c, payload).status_code == 200
    assert not c.get("/api/billing/status").json()["active"]
    with s() as db:
        assert db.get(billing.Receipt, "charge1").state == "refunded"


def test_reconcile_outgoing_only(client, monkeypatch):
    c, s, active, calls, fail = client
    oid, payload = paid(client)
    active["id"] = 2
    fail["refund"] = True
    assert (
        c.post(
            f"/api/billing/admin/orders/{oid}/refund",
            json={"confirm": True, "reason": "Owner request"},
        ).status_code
        == 502
    )
    p = f"/api/billing/admin/orders/{oid}/reconcile"
    partner = {
        "type": "user",
        "transaction_type": "invoice_payment",
        "user": {"id": 123456},
        "invoice_payload": payload,
    }

    def history(direction):
        return lambda method, data: {
            "transactions": [{"id": "charge1", "amount": 149, direction: partner}]
        }

    monkeypatch.setattr(billing, "telegram", history("source"))
    assert c.post(p).json()["status"] == "refund_pending"
    monkeypatch.setattr(billing, "telegram", history("receiver"))
    assert c.post(p).json()["status"] == "refunded"
