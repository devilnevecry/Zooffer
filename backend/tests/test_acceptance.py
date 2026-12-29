"""Independent acceptance against the integrated FastAPI app and isolated test DB.
Run only with APP_ENV=test and ZOOFFER_ACCEPTANCE=1. Database must be expendable.
Do not run against production. Payment transport is replaced before invoking payment.
"""

import concurrent.futures
import os
import uuid
import json
import time
import datetime as dt

import pytest

if os.getenv("APP_ENV") != "test" or os.getenv("ZOOFFER_ACCEPTANCE") != "1":
    pytest.skip(
        "Requires explicit isolated acceptance environment", allow_module_level=True
    )

from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture
def client():
    with TestClient(app, raise_server_exceptions=True) as client:
        yield client


def expect(r, statuses=(200, 201, 204)):
    assert r.status_code in statuses, (
        r.request.method,
        r.request.url.path,
        r.status_code,
        r.text[:1000],
    )
    return r.json() if r.content else None


def denied(r):
    return expect(r, (400, 401, 403, 404, 409, 422))


def account(client, suffix=None, **overrides):
    suffix = suffix or uuid.uuid4().hex[:12]
    body = dict(
        name="Acceptance " + suffix,
        email=suffix + "@example.com",
        password="Synthetic-password-17",
        city="Саратов",
        adult=True,
        terms=True,
        privacy=True,
    )
    body.update(overrides)
    data = expect(client.post("/api/auth/register", json=body))
    return data["user"], {"Authorization": "Bearer " + data["token"]}, body


def pet(client, h, name, sex="male", **overrides):
    body = dict(
        name=name,
        species="dog",
        breed="Poodle",
        sex=sex,
        age_months=36,
        city="Саратов",
        bio="Synthetic QA pet",
        breeding=True,
        health_checked=True,
        vaccinated=True,
        pedigree=True,
        welfare_agreed=True,
    )
    body.update(overrides)
    return expect(client.post("/api/pets", headers=h, json=body))


def ids(body):
    if isinstance(body, dict):
        body = body["items"]
    return {item["id"] for item in body}


def test_auth_consent_and_bearer(client):
    denied(client.get("/api/me"))
    for missing in ("adult", "terms", "privacy"):
        body = dict(
            name="QA",
            email=uuid.uuid4().hex + "@example.com",
            password="Synthetic-password-17",
            city="Саратов",
            adult=True,
            terms=True,
            privacy=True,
        )
        body[missing] = False
        denied(client.post("/api/auth/register", json=body))
    user, headers, body = account(client)
    assert expect(client.get("/api/me", headers=headers))["id"] == user["id"]
    denied(
        client.post(
            "/api/auth/login",
            json=dict(email=body["email"], password="wrong-password-17"),
        )
    )
    response = expect(
        client.post(
            "/api/auth/login", json=dict(email=body["email"], password=body["password"])
        )
    )
    assert response["user"]["id"] == user["id"]
    denied(client.get("/api/me", headers={"Authorization": "Bearer forged-token"}))
    expect(
        client.post(
            "/api/auth/telegram",
            json=dict(
                init_data="user=%7B%22id%22%3A17%7D&hash=fake",
                adult=True,
                terms=True,
                privacy=True,
                city="Саратов",
            ),
        ),
        (401, 403, 422, 503),
    )
    # Cookie or cross-origin state changes without bearer must never authenticate.
    denied(
        client.post(
            "/api/pets", headers={"Origin": "https://attacker.example"}, json={}
        )
    )
    expect(client.post("/api/auth/logout", headers=headers))
    denied(client.get("/api/me", headers=headers))


def test_matching_privacy_idor_and_replay(client):
    ua, a, _ = account(client)
    ub, b, bodyb = account(client)
    uc, c, _ = account(client)
    p = pet(client, a, "A")
    q = pet(client, b, "B", "female")
    same = pet(client, c, "Same-sex")
    foreign = pet(client, c, "Different breed", "female", breed="Beagle")
    # The invalid animal may be saved as a non-eligible profile or rejected at creation.
    bad_body = dict(
        name="Underage",
        species="dog",
        breed="Poodle",
        sex="female",
        age_months=3,
        city="Саратов",
        bio="",
        breeding=True,
        health_checked=False,
        vaccinated=True,
        pedigree=True,
        welfare_agreed=True,
    )
    bad = client.post("/api/pets", headers=c, json=bad_body)
    assert bad.status_code in (200, 201, 400, 403, 409, 422), bad.text
    denied(client.patch(f"/api/pets/{q['id']}", headers=a, json={"name": "IDOR"}))
    denied(client.delete(f"/api/pets/{q['id']}", headers=a))
    denied(client.get(f"/api/discovery?pet_id={q['id']}", headers=a))
    feed = expect(client.get(f"/api/discovery?pet_id={p['id']}", headers=a))
    visible = ids(feed)
    assert (
        q["id"] in visible
        and same["id"] not in visible
        and foreign["id"] not in visible
    )
    if bad.status_code in (200, 201):
        assert bad.json()["id"] not in visible
        denied(
            client.post(
                "/api/swipes",
                headers=a,
                json={
                    "pet_id": p["id"],
                    "target_id": bad.json()["id"],
                    "action": "like",
                },
            )
        )
    assert bodyb["email"] not in json.dumps(feed)
    denied(
        client.post(
            "/api/swipes",
            headers=c,
            json={"pet_id": p["id"], "target_id": q["id"], "action": "like"},
        )
    )

    # Concurrent reciprocal requests must produce exactly one match; replay must not duplicate.
    def swipe(h, first, second):
        return expect(
            client.post(
                "/api/swipes",
                headers=h,
                json={"pet_id": first, "target_id": second, "action": "like"},
            )
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(swipe, a, p["id"], q["id"])
        f2 = executor.submit(swipe, b, q["id"], p["id"])
        results = [f1.result(), f2.result()]
    assert any(x.get("match_id") for x in results), results
    swipe(a, p["id"], q["id"])
    swipe(b, q["id"], p["id"])
    ma, mb = (
        expect(client.get("/api/matches", headers=a)),
        expect(client.get("/api/matches", headers=b)),
    )
    assert len(ma) == len(mb) == 1 and ma[0]["id"] == mb[0]["id"], (ma, mb)
    mid = ma[0]["id"]
    denied(client.get(f"/api/matches/{mid}/messages", headers=c))
    denied(
        client.post(f"/api/matches/{mid}/messages", headers=c, json={"text": "IDOR"})
    )
    expect(
        client.post(
            f"/api/matches/{mid}/messages",
            headers=a,
            json={"text": "Synthetic conversation"},
        )
    )
    assert any(
        x["text"] == "Synthetic conversation"
        for x in expect(client.get(f"/api/matches/{mid}/messages", headers=b))
    )
    expect(
        client.post(
            "/api/reports",
            headers=a,
            json={"target_user_id": ub["id"], "reason": "Synthetic QA report"},
        )
    )
    expect(client.post(f"/api/blocks/{ub['id']}", headers=a))
    assert q["id"] not in ids(
        expect(client.get(f"/api/discovery?pet_id={p['id']}", headers=a))
    )
    denied(
        client.post(f"/api/matches/{mid}/messages", headers=b, json={"text": "Blocked"})
    )
    denied(client.get(f"/api/matches/{mid}/messages", headers=b))


def test_own_account_data_and_deletion(client):
    a, h, body = account(client)
    b, hb, bodyb = account(client)
    pet(client, h, "Exportable", breeding=False)
    data = expect(client.get("/api/me/export", headers=h))
    assert bodyb["email"] not in json.dumps(data)
    assert body["password"] not in json.dumps(data)
    expect(client.delete("/api/me", headers=h))
    denied(client.get("/api/me", headers=h))
    assert expect(client.get("/api/me", headers=hb))["id"] == b["id"]


def promote(user_id, **fields):
    from app.db import SessionLocal
    from app.auth import User

    with SessionLocal() as db:
        row = db.get(User, user_id)
        for k, v in fields.items():
            setattr(row, k, v)
        db.commit()


def staff_mfa(client, uid, headers, monkeypatch):
    from app.auth import totp

    secret = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
    monkeypatch.setenv("ADMIN_TOTP_SECRETS", json.dumps({str(uid): secret}))
    denied(client.get("/api/admin/reports", headers=headers))
    expect(
        client.post(
            "/api/auth/mfa",
            headers=headers,
            json={"code": totp(secret, int(time.time()) // 30)},
        )
    )


def test_community_privacy_moderation_and_walks(client, monkeypatch):
    ua, a, _ = account(client)
    ub, b, _ = account(client)
    uc, c, _ = account(client)
    promote(uc["id"], role="admin")
    staff_mfa(client, uc["id"], c, monkeypatch)
    base = "/api/community"
    denied(client.get(base + "/admin/review", headers=b))
    post = expect(
        client.post(
            base + "/feed",
            headers=a,
            json={
                "body": "Synthetic moderation item",
                "kind": "post",
                "city": "Саратов",
            },
        )
    )
    assert post["id"] not in ids(expect(client.get(base + "/feed", headers=b)))
    denied(
        client.patch(
            base + f"/admin/review/post/{post['id']}",
            headers=b,
            json={"status": "approved", "reason": "No permission"},
        )
    )
    expect(
        client.patch(
            base + f"/admin/review/post/{post['id']}",
            headers=c,
            json={"status": "approved", "reason": "QA synthetic"},
        )
    )
    assert post["id"] in ids(expect(client.get(base + "/feed", headers=b)))
    for _ in range(2):
        expect(
            client.put(
                base + f"/feed/{post['id']}/reaction", headers=b, json={"active": True}
            )
        )
    expect(
        client.put(
            base + f"/feed/{post['id']}/bookmark", headers=b, json={"active": True}
        )
    )
    assert post["id"] in ids(expect(client.get(base + "/bookmarks", headers=b)))
    expect(
        client.post(
            base + f"/feed/{post['id']}/comments",
            headers=b,
            json={"body": "Synthetic comment"},
        )
    )
    lost = expect(
        client.post(
            base + "/lost",
            headers=a,
            json={
                "title": "Synthetic missing pet",
                "description": "Synthetic lost pet QA",
                "city": "Саратов",
                "district": "Центр",
                "pet_name": "QA",
                "lat": 51.531234,
                "lon": 46.001234,
            },
        )
    )
    expect(
        client.patch(
            base + f"/admin/review/lost/{lost['id']}",
            headers=c,
            json={"status": "approved", "reason": "QA synthetic"},
        )
    )
    visible = [
        x
        for x in expect(client.get(base + "/lost", headers=b))["items"]
        if x["id"] == lost["id"]
    ][0]
    assert visible["lat"] == round(51.531234, 2) and visible["lon"] == round(
        46.001234, 2
    ), visible
    denied(
        client.patch(
            base + f"/lost/{lost['id']}", headers=b, json={"status": "resolved"}
        )
    )
    expect(
        client.post(
            base + f"/lost/{lost['id']}/sightings",
            headers=b,
            json={
                "description": "Synthetic sighting",
                "district": "Центр",
                "lat": 51.53123,
                "lon": 46.00456,
            },
        )
    )
    denied(client.get(base + f"/lost/{lost['id']}/sightings", headers=b))
    expect(client.get(base + f"/lost/{lost['id']}/sightings", headers=a))
    expect(
        client.patch(
            base + f"/lost/{lost['id']}", headers=a, json={"status": "resolved"}
        )
    )
    now = dt.datetime.now(dt.timezone.utc)
    expired = {
        "title": "Expired QA walk",
        "city": "Саратов",
        "district": "Центр",
        "starts_at": (now - dt.timedelta(hours=3)).isoformat(),
        "ends_at": (now - dt.timedelta(hours=2)).isoformat(),
    }
    denied(client.post(base + "/walks", headers=a, json=expired))
    walk = expect(
        client.post(
            base + "/walks",
            headers=a,
            json={
                **expired,
                "title": "Future QA walk",
                "starts_at": (now + dt.timedelta(hours=1)).isoformat(),
                "ends_at": (now + dt.timedelta(hours=2)).isoformat(),
                "lat": 51.531234,
                "lon": 46.001234,
            },
        )
    )
    denied(client.delete(base + f"/walks/{walk['id']}", headers=b))
    expect(client.delete(base + f"/walks/{walk['id']}", headers=a))
    assert walk["id"] not in ids(expect(client.get(base + "/walks", headers=b)))


def test_stars_fake_payer_replay_and_refund(client, monkeypatch):
    from app import billing
    from fastapi import HTTPException

    payer, h, _ = account(client)
    admin, ha, _ = account(client)
    fake_tg = int(uuid.uuid4().hex[:12], 16)
    promote(payer["id"], telegram_id=fake_tg)
    promote(admin["id"], role="admin")
    staff_mfa(client, admin["id"], ha, monkeypatch)
    for k, v in {
        "TELEGRAM_STARS_ENABLED": "true",
        "TELEGRAM_BOT_TOKEN": "fixture-only-token",
        "TELEGRAM_WEBHOOK_SECRET": "fixture-secret-1234567890",
        "STARS_PLUS_XTR": "149",
        "APP_URL": "https://example.test",
        "SUPPORT_URL": "https://example.test/support",
    }.items():
        monkeypatch.setenv(k, v)
    calls = []

    def fake(method, data):
        calls.append((method, data))
        if method == "createInvoiceLink":
            return "https://t.me/$SyntheticFixture"
        if method == "answerPreCheckoutQuery":
            return True
        if method == "refundStarPayment":
            raise HTTPException(502, "Synthetic uncertain refund")
        if method == "getStarTransactions":
            return {"transactions": []}
        raise AssertionError("Unexpected provider call " + method)

    monkeypatch.setattr(billing, "telegram", fake)
    secret = {"X-Telegram-Bot-Api-Secret-Token": "fixture-secret-1234567890"}
    inv = expect(
        client.post("/api/billing/invoice", headers=h, json={"plan_code": "plus"})
    )
    payload = calls[0][1]["payload"]
    assert (
        calls[0][1]["currency"] == "XTR" and calls[0][1]["prices"][0]["amount"] == 149
    )
    oid = inv["order_id"]
    assert expect(client.get("/api/billing/status", headers=h))["active"] is False
    pre = {
        "id": "synthetic-" + uuid.uuid4().hex,
        "from": {"id": fake_tg},
        "currency": "XTR",
        "total_amount": 149,
        "invoice_payload": payload,
    }
    bad = {**pre, "from": {"id": fake_tg + 1}}
    denied(client.post("/api/telegram/webhook", json={"pre_checkout_query": pre}))
    expect(
        client.post(
            "/api/telegram/webhook", headers=secret, json={"pre_checkout_query": bad}
        )
    )
    assert calls[-1][1]["ok"] is False
    expect(
        client.post(
            "/api/telegram/webhook", headers=secret, json={"pre_checkout_query": pre}
        )
    )
    assert calls[-1][1]["ok"] is True
    pay = {
        "currency": "XTR",
        "total_amount": 149,
        "invoice_payload": payload,
        "telegram_payment_charge_id": uuid.uuid4().hex,
    }
    envelope = {"message": {"from": {"id": fake_tg}, "successful_payment": pay}}
    wrong = {
        "message": {
            "from": {"id": fake_tg + 1},
            "successful_payment": {
                **pay,
                "telegram_payment_charge_id": uuid.uuid4().hex,
            },
        }
    }
    expect(client.post("/api/telegram/webhook", headers=secret, json=wrong))
    assert expect(client.get("/api/billing/status", headers=h))["active"] is False
    for _ in range(2):
        expect(client.post("/api/telegram/webhook", headers=secret, json=envelope))
    status = expect(client.get("/api/billing/status", headers=h))
    assert status["active"] is True and status["auto_renew"] is False
    expiry = dt.datetime.fromisoformat(status["expires_at"])
    assert 29 <= (expiry - dt.datetime.now(dt.timezone.utc)).days <= 30
    assert expect(client.get("/api/billing/badge/" + str(payer["id"])))["premium_badge"]
    refund = f"/api/billing/admin/orders/{oid}/refund"
    denied(
        client.post(
            refund, headers=h, json={"confirm": True, "reason": "Synthetic QA refund"}
        )
    )
    denied(
        client.post(
            refund, headers=ha, json={"confirm": False, "reason": "Synthetic QA refund"}
        )
    )
    result = client.post(
        refund, headers=ha, json={"confirm": True, "reason": "Synthetic QA refund"}
    )
    assert result.status_code in (200, 202, 502), result.text
    denied(
        client.post(
            refund, headers=ha, json={"confirm": True, "reason": "Synthetic QA refund"}
        )
    )
    assert [x[0] for x in calls].count("refundStarPayment") == 1
    # Official signed refund event confirms access revocation, no second provider refund call.
    expect(
        client.post(
            "/api/telegram/webhook",
            headers=secret,
            json={"message": {"from": {"id": fake_tg}, "refunded_payment": pay}},
        )
    )
    assert expect(client.get("/api/billing/status", headers=h))["active"] is False


def test_media_export_delete_and_cross_module_cascade(client, monkeypatch):
    from PIL import Image
    from io import BytesIO
    from app.db import SessionLocal
    from app.social import Entry, Action
    from app.billing import SearchPreset
    from app.core import MEDIA_ROOT
    from sqlalchemy import select

    ua, a, bodya = account(client)
    ub, b, bodyb = account(client)
    admin, h, _ = account(client)
    promote(admin["id"], role="admin")
    staff_mfa(client, admin["id"], h, monkeypatch)
    p = pet(client, a, "Media QA", breeding=True)
    photo = BytesIO()
    pic = Image.new("RGB", (96, 64), "red")
    exif = Image.Exif()
    exif[270] = "private synthetic EXIF"
    pic.save(photo, format="JPEG", exif=exif)
    file = ("qa.jpg", photo.getvalue(), "image/jpeg")
    path = f"/api/pets/{p['id']}/photo"
    denied(client.post(path, headers=b, files={"file": file}))
    denied(
        client.post(
            path, headers=a, files={"file": ("bad.jpg", b"not a picture", "image/jpeg")}
        )
    )
    uploaded = expect(client.post(path, headers=a, files={"file": file}))
    url = uploaded["photo_url"]
    denied(client.get(url))
    r = client.get(url, headers=b)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    with Image.open(BytesIO(r.content)) as clean:
        assert not clean.getexif() and clean.size == (96, 64)
    assert "no-store" in r.headers["cache-control"]
    entry = expect(
        client.post(
            "/api/community/feed",
            headers=a,
            json={"body": "Synthetic owned entry", "kind": "post", "city": "Саратов"},
        )
    )
    eid = entry["id"]
    photo_url = f"/api/community/entries/{eid}/photo"
    denied(client.post(photo_url, headers=b, files={"file": file}))
    expect(client.post(photo_url, headers=a, files={"file": file}))
    denied(client.get(photo_url, headers=b))
    expect(
        client.patch(
            f"/api/community/admin/review/post/{eid}",
            headers=h,
            json={"status": "approved", "reason": "Synthetic photo review"},
        )
    )
    photo_response = client.get(photo_url, headers=b)
    assert (
        photo_response.status_code == 200
        and not Image.open(BytesIO(photo_response.content)).getexif()
    )
    expect(
        client.put(
            f"/api/community/feed/{eid}/bookmark", headers=b, json={"active": True}
        )
    )
    # Replacing an approved photo requeues content; another user cannot get the replacement.
    expect(client.post(photo_url, headers=a, files={"file": file}))
    denied(client.get(photo_url, headers=b))
    preset = expect(
        client.post(
            "/api/billing/presets",
            headers=a,
            json={"name": "Synthetic own preset", "city": "Саратов", "breed": "Poodle"},
        )
    )
    exported = expect(client.get("/api/me/export", headers=a))
    assert eid in ids(exported["social"]["entries"])
    assert preset["id"] in ids(exported["billing"]["presets"])
    assert bodyb["email"] not in json.dumps(exported)
    assert (MEDIA_ROOT / url.rsplit("/", 1)[-1]).is_file()
    expect(client.delete("/api/me", headers=a))
    denied(client.get(url, headers=b))
    denied(client.get(photo_url, headers=b))
    assert not (MEDIA_ROOT / url.rsplit("/", 1)[-1]).exists()
    with SessionLocal() as db:
        assert db.get(Entry, eid) is None and db.get(SearchPreset, preset["id"]) is None
        assert not db.scalars(select(Action).where(Action.entry_id == eid)).all()


def test_production_opt_in_gates(client, monkeypatch):
    import hashlib, hmac
    from urllib.parse import urlencode

    token = "fixture-only-production-test-token"
    ua, a, _ = account(client)
    ub, b, _ = account(client)
    p = pet(client, a, "Own profile")
    q = pet(client, b, "Foreign profile", "female")
    from PIL import Image
    from io import BytesIO

    buf = BytesIO()
    Image.new("RGB", (20, 20), "blue").save(buf, format="PNG")
    image_url = expect(
        client.post(
            f"/api/pets/{q['id']}/photo",
            headers=b,
            files={"file": ("fixture.png", buf.getvalue(), "image/png")},
        )
    )["photo_url"]
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("PUBLIC_SIGNUPS_ENABLED", "false")
    monkeypatch.setenv("BREEDING_MATCH_ENABLED", "false")
    monkeypatch.setenv("TELEGRAM_STARS_ENABLED", "false")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", token)
    config = expect(client.get("/api/auth/config"))
    assert (
        config["email_enabled"] is False
        and config["signups_enabled"] is False
        and config["matching_enabled"] is False
    )
    body = {
        "email": "production-fixture@example.com",
        "password": "Synthetic-password-17",
        "name": "Fixture",
        "city": "Саратов",
        "adult": True,
        "terms": True,
        "privacy": True,
        "legal_version": "2026-12-v2",
    }
    expect(client.post("/api/auth/register", json=body), (503,))
    expect(client.get(f"/api/discovery?pet_id={p['id']}", headers=a), (503,))
    expect(
        client.post(
            "/api/swipes",
            headers=a,
            json={"pet_id": p["id"], "target_id": q["id"], "action": "like"},
        ),
        (503,),
    )
    denied(client.get(f"/api/pets/{q['id']}", headers=a))
    denied(client.get(image_url, headers=a))
    assert client.get(image_url, headers=b).status_code == 200
    assert expect(client.get(f"/api/pets/{p['id']}", headers=a))["id"] == p["id"]
    assert expect(client.get("/api/billing/plans"))["enabled"] is False

    def init_data():
        fields = {
            "auth_date": str(int(time.time())),
            "user": json.dumps(
                {"id": int(uuid.uuid4().hex[:12], 16), "first_name": "Fixture"}
            ),
        }
        signed = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
        secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        fields["hash"] = hmac.new(secret, signed.encode(), hashlib.sha256).hexdigest()
        return urlencode(fields)

    tg = {k: body[k] for k in ("adult", "terms", "privacy", "city", "legal_version")}
    tg["init_data"] = init_data()
    expect(client.post("/api/auth/telegram", json=tg), (503,))
    monkeypatch.setenv("PUBLIC_SIGNUPS_ENABLED", "true")
    expect(client.post("/api/auth/telegram", json={**tg, "init_data": init_data()}))
    monkeypatch.setenv("BREEDING_MATCH_ENABLED", "true")
    assert q["id"] in ids(
        expect(client.get(f"/api/discovery?pet_id={p['id']}", headers=a))
    )
