from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from zooffer import directory
from zooffer.config import settings
from zooffer.db import Conn, one

from qa.helpers import API, account, approve, other, staff, upload


def data(**extra: Any) -> dict[str, Any]:
    return {
        "key": str(uuid4()),
        "kind": "service",
        "district": "volzhskiy",
        "title": "Учебная стрижка",
        "organization": "Учебный центр",
        "category": "grooming",
        "body": "Только по предварительной записи",
        "details": "По будням утром",
        "representative": True,
    } | extra


def submit(client: httpx.Client, **changes: Any) -> str:
    r = client.post(API + "/directory", json=data(**changes))
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def check(admin: httpx.Client, item: str, action: str = "verify") -> None:
    res = admin.post(
        f"{API}/staff/directory/{item}/check",
        json={
            "revision": 1,
            "action": action,
            "reason": "QA только",
            "check_ref": "QA-TEST",
            "until": (datetime.now(UTC) + timedelta(days=15)).isoformat(),
        },
    )
    assert res.status_code == 200, res.text


def slot() -> str:
    return (
        (datetime.now(UTC) + timedelta(days=1))
        .replace(minute=30, second=0, microsecond=0)
        .isoformat()
    )


def request_body(**extra: Any) -> dict[str, Any]:
    return {
        "key": str(uuid4()),
        "body": "Запрос на стрижку",
        "channel": "app",
        "slot": slot(),
    } | extra


def test_independent_verification_and_access(client: httpx.Client, db: Conn) -> None:
    account(client, 1)
    with other() as b, other() as admin, other() as mod:
        account(b, 2)
        staff(admin, db, 4, "admin")
        staff(mod, db)
        for wrong in (
            {"category": "food"},
            {"kind": "shelter"},
            {"representative": False},
            {"details": "http://example.test"},
            {"media_id": upload(b)},
        ):
            assert client.post(API + "/directory", json=data(**wrong)).status_code in (404, 422)
        item = submit(client, media_id=upload(client))
        path = API + "/directory/" + item
        assert b.get(path).status_code == b.get(path + "/image").status_code == 404
        assert b.get(API + "/directory?kind=service").json() == []
        assert b.post(path + "/requests", json=request_body()).status_code == 404
        assert (
            b.get(API + "/staff/directory").status_code
            == mod.get(API + "/staff/directory").status_code
            == 403
        )
        assert mod.get(API + "/staff/queue").json() == []
        decision = {"approved": True, "revision": 1, "reason": "QA review"}
        assert mod.post(f"{API}/staff/queue/{item}/decide", json=decision).status_code == 404
        assert admin.get(API + "/staff/directory").json()[0]["id"] == item
        assert (
            admin.post(
                f"{API}/staff/directory/{item}/check",
                json={"action": "verify", "reason": "No evidence", "revision": 1},
            ).status_code
            == 422
        )
        own = submit(admin)
        assert (
            admin.post(
                f"{API}/staff/directory/{own}/check",
                json={"action": "reject", "reason": "Self review", "revision": 1},
            ).status_code
            == 404
        )
        check(admin, item)
        assert mod.get(API + "/staff/queue").json()[0]["details"] == "По будням утром"
        assert b.get(path).status_code == 404
        approve(mod, item)
        assert "check_ref" not in b.get(path).json()
        assert b.get(path + "/image").is_success
        assert b.get(API + "/directory?kind=service&search=центр").json()[0]["verified"]
        assert b.get(API + "/directory?kind=service&district=kirovskiy").json() == []
        assert b.put(path + "/availability", json={"enabled": False}).status_code == 404
        assert b.post(path + "/close").status_code == 404
        assert client.put(path + "/availability", json={"enabled": False}).is_success
        assert b.post(path + "/requests", json=request_body()).status_code == 409
        assert client.put(path + "/availability", json={"enabled": True}).is_success
        assert b.post(path + "/requests", json=request_body()).status_code == 201
        check(admin, item, "revoke")
        assert b.get(path).status_code == b.get(path + "/image").status_code == 404
        assert b.get(API + "/requests").json()[0]["state"] == "cancelled"
        assert one(db, "SELECT count(*) n FROM staff_audit WHERE target=%s", (item,))["n"] == 3


def test_concurrent_booking_access_and_confirmed_interaction(
    client: httpx.Client, db: Conn
) -> None:
    account(client, 1)
    with other() as b, other() as c, other() as admin, other() as mod:
        account(b, 2)
        account(c, 3)
        staff(admin, db, 4, "admin")
        staff(mod, db)
        item = submit(client)
        check(admin, item)
        approve(mod, item)
        path = API + "/directory/" + item
        url = path + "/requests"
        assert client.post(url, json=request_body()).status_code == 404
        for bad in (
            {"slot": None},
            {"slot": datetime.now(UTC).isoformat()},
            {"price": 100},
            {"body": "@username"},
        ):
            assert b.post(url, json=request_body(**bad)).status_code == 422
        body = request_body()
        first = b.post(url, json=body)
        assert first.status_code == 201, first.text
        assert b.post(url, json=body).json() == first.json()
        assert b.post(url, json=request_body()).status_code == 409
        second = c.post(url, json=request_body(slot=body["slot"]))
        urls = [API + "/requests/" + r.json()["id"] for r in (first, second)]
        note = {"key": str(uuid4()), "body": "Уточнение заявки"}
        assert c.get(urls[0]).status_code == c.get(urls[0] + "/notes").status_code == 404
        assert c.put(urls[0], json={"state": "cancelled"}).status_code == 404
        assert b.put(urls[0], json={"state": "accepted"}).status_code == 403
        assert b.post(urls[0] + "/notes", json=note).status_code == 409
        with ThreadPoolExecutor(2) as pool:
            results = list(
                pool.map(lambda order: client.put(order, json={"state": "accepted"}), urls)
            )
        assert sorted(r.status_code for r in results) == [200, 409]
        winner = 0 if results[0].is_success else 1
        assert results[1 - winner].json()["detail"] == "slot_taken"
        peer = (b, c)[winner]
        order = urls[winner]
        assert peer.get(order).json()["state"] == "accepted"
        assert client.put(urls[1 - winner], json={"state": "declined"}).is_success
        assert peer.post(order + "/notes", json=note).status_code == 201
        assert client.get(order + "/notes").json()[0]["body"] == note["body"]
        assert note["body"].encode() not in one(db, "SELECT sealed FROM request_note")["sealed"]
        assert client.put(order, json={"state": "performed"}).status_code == 409
        assert peer.post(order + "/review", json=note).status_code == 403
        db.execute("UPDATE service_request SET slot=now()-interval '1 hour' WHERE state='accepted'")
        assert client.put(order, json={"state": "performed"}).is_success
        assert client.put(order, json={"state": "completed"}).status_code == 403
        assert peer.put(order, json={"state": "completed"}).is_success
        assert peer.put(order, json={"state": "cancelled"}).status_code == 409
        assert client.post(order + "/review", json=note).status_code == 403
        review = {"key": str(uuid4()), "body": "QA проверка доступа к отзыву"}
        entry = peer.post(order + "/review", json=review).json()["id"]
        assert peer.post(order + "/review", json=review | {"key": str(uuid4())}).status_code == 409
        assert client.get(path + "/reviews").json() == []
        approve(mod, entry)
        assert client.get(path + "/reviews").json()[0]["body"] == review["body"]
        assert len(peer.get(API + "/me/export").json()["records"]["request_notes"]) == 1
        assert peer.post(order + "/flag", json={"reason": "", "action": "block"}).is_success
        assert client.get(order + "/notes").status_code == peer.get(path).status_code == 404


def test_special_categories_expire_without_worker(
    client: httpx.Client, db: Conn, monkeypatch: pytest.MonkeyPatch
) -> None:
    account(client, 1)
    with other() as b, other() as admin, other() as mod:
        account(b, 2)
        staff(admin, db, 4, "admin")
        staff(mod, db)
        for kind, category in (("shelter", "shelter"), ("product", "gear")):
            item = submit(client, kind=kind, category=category)
            check(admin, item)
            approve(mod, item)
            url = API + "/directory/" + item + "/requests"
            assert b.post(url, json=request_body()).status_code == 422
            assert b.post(url, json=request_body(slot=None)).status_code == 201
            db.execute(
                "UPDATE listing SET verified_until=now()-interval '1 minute' WHERE id=%s", (item,)
            )
            assert b.get(API + "/directory/" + item).status_code == 404
            assert b.get(API + "/directory?kind=" + kind).json() == []
            order = API + "/requests/" + client.get(API + "/requests").json()[0]["id"]
            assert client.put(order, json={"state": "accepted"}).status_code == 409
            assert b.put(order, json={"state": "cancelled"}).is_success
    off = settings().model_copy(update={"catalog": False})
    monkeypatch.setattr(directory, "settings", lambda: off)
    with pytest.raises(HTTPException) as missing:
        directory.gate("product")
    assert missing.value.status_code == 404
