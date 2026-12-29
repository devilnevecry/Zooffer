import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.db import Base, engine, SessionLocal
from app.auth import User, totp
from app.main import app
from app.migrate import migrate
import time, json, hashlib, hmac
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor


@pytest.fixture(autouse=True)
def reset():
    assert os.getenv("APP_ENV") == "test"
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS schema_version"))
        Base.metadata.drop_all(c)
    migrate()
    migrate()
    yield


c = TestClient(app)


def reg(n):
    r = c.post(
        "/api/auth/register",
        json={
            "email": f"user{n}@example.com",
            "password": "validPassword12!",
            "name": f"Владелец {n}",
            "city": "Саратов",
            "adult": True,
            "terms": True,
            "privacy": True,
        },
    )
    assert r.status_code == 201, r.text
    d = r.json()
    return d["user"]["id"], {"Authorization": "Bearer " + d["token"]}


def pet(h, sex, **extras):
    r = c.post(
        "/api/pets",
        headers=h,
        json={
            "name": "Луна",
            "species": "dog",
            "breed": "Лабрадор",
            "sex": sex,
            "age_months": 36,
            "city": "Саратов",
            "breeding": True,
            "health_checked": True,
            "vaccinated": True,
            "pedigree": True,
            "welfare_agreed": True,
            **extras,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def swipe(h, a, b):
    return c.post(
        "/api/swipes", headers=h, json={"pet_id": a, "target_id": b, "action": "like"}
    )


def test_auth():
    _, h = reg(1)
    assert c.get("/api/me", headers=h).status_code == 200
    assert (
        c.post(
            "/api/auth/login", json={"email": "user1@example.com", "password": "wrong"}
        ).status_code
        == 401
    )
    assert c.post("/api/auth/logout", headers=h).status_code == 204
    assert c.get("/api/me", headers=h).status_code == 401
    assert (
        c.post(
            "/api/auth/register", headers={"Origin": "https://example.invalid"}, json={}
        ).status_code
        == 403
    )


def test_matching_block_delete():
    x, h = reg(1)
    y, j = reg(2)
    _, other = reg(3)
    a, b = pet(h, "male"), pet(j, "female")
    assert c.get(f"/api/discovery?pet_id={a}", headers=h).json()[0]["id"] == b
    assert c.get(f"/api/discovery?pet_id={a}", headers=j).status_code == 404
    assert swipe(h, a, b).json()["match_id"] is None
    mid = swipe(j, b, a).json()["match_id"]
    assert mid
    assert swipe(h, a, b).json()["match_id"] == mid
    assert (
        c.post(
            f"/api/matches/{mid}/messages", json={"text": "Проверка"}, headers=h
        ).status_code
        == 201
    )
    assert c.get(f"/api/matches/{mid}/messages", headers=other).status_code == 404
    assert c.post(f"/api/blocks/{y}", headers=h).status_code == 204
    assert c.get(f"/api/matches/{mid}/messages", headers=j).status_code == 404
    assert c.get(f"/api/pets/{a}", headers=j).status_code == 404
    assert c.delete("/api/me", headers=h).status_code == 204
    assert c.get("/api/me", headers=h).status_code == 401


def test_welfare():
    _, h = reg(1)
    _, j = reg(2)
    a = pet(h, "male", age_months=12)
    b = pet(j, "female")
    assert c.get(f"/api/discovery?pet_id={a}", headers=h).status_code == 422
    assert swipe(j, b, a).status_code == 422


def test_staff(monkeypatch):
    uid, h = reg(1)
    secret = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
    with SessionLocal() as db:
        u = db.get(User, uid)
        u.role = "admin"
        db.commit()
    monkeypatch.setenv("ADMIN_TOTP_SECRETS", json.dumps({str(uid): secret}))
    assert c.get("/api/admin/reports", headers=h).status_code == 403
    code = totp(secret, int(time.time()) // 30)
    assert c.post("/api/auth/mfa", headers=h, json={"code": code}).status_code == 200
    assert c.post("/api/auth/mfa", headers=h, json={"code": code}).status_code == 403
    assert c.get("/api/admin/reports", headers=h).status_code == 200


def test_telegram_replay(monkeypatch):
    token = "12345:synthetic_test_only"
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", token)
    fields = {
        "auth_date": str(int(time.time())),
        "user": json.dumps({"id": 1234, "first_name": "Тест"}),
    }
    signed = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, signed.encode(), hashlib.sha256).hexdigest()
    data = {
        "init_data": urlencode(fields),
        "adult": True,
        "terms": True,
        "privacy": True,
        "city": "Саратов",
    }
    assert c.post("/api/auth/telegram", json=data).status_code == 200
    assert c.post("/api/auth/telegram", json=data).status_code == 409


@pytest.mark.skipif(
    engine.dialect.name != "postgresql", reason="requires actual PostgreSQL row locks"
)
def test_concurrent_mutual():
    _, h = reg(1)
    _, j = reg(2)
    a, b = pet(h, "male"), pet(j, "female")
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(lambda i: swipe(h, a, b) if i % 2 else swipe(j, b, a), range(16))
        )
    assert all(r.status_code == 200 for r in results), [r.text for r in results]
    assert len(c.get("/api/matches", headers=h).json()) == 1
