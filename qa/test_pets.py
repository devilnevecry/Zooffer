import io
from datetime import date
from uuid import uuid4

import httpx
from PIL import Image
from zooffer.db import Conn, one
from zooffer.pets import months

from qa.helpers import API, account, approve, image_bytes, other, pet, pet_body, staff, upload


def test_media_quarantine_and_ownership(client: httpx.Client, db: Conn) -> None:
    account(client, 101)
    with other() as bob:
        account(bob, 102)
        for kind in ("proof", "photo", "vault"):
            item = upload(client, kind)
            url = API + "/media/" + item
            assert bob.get(url).status_code == bob.delete(url).status_code == 404
            data = client.get(url)
            assert (
                data.headers["content-type"] == "image/jpeg"
                and "no-store" in data.headers["cache-control"]
            )
            decoded = Image.open(io.BytesIO(data.content))
            assert decoded.size == (36, 60) and not decoded.getexif()
            assert b"TEST-PRIVATE-LOCATION" not in data.content
            assert (
                data.content
                not in one(db, "SELECT sealed FROM media WHERE id=%s", (item,))["sealed"]
            )
            assert bob.post(API + "/pets", json=pet_body(media_id=item)).status_code == 404
            if kind != "photo":
                assert client.post(API + "/pets", json=pet_body(media_id=item)).status_code == 404
            assert client.delete(url).status_code == 200
            assert client.get(url).status_code == 404


def test_image_limits(client: httpx.Client) -> None:
    account(client, 103)
    bomb = io.BytesIO()
    Image.new("L", (3300, 3000)).save(bomb, "PNG")
    for payload, mime, status in [
        (b"<svg></svg>", "image/jpeg", 422),
        (b"gif", "image/gif", 422),
        (image_bytes(), "image/png", 422),
        (b"x" * 5300000, "image/jpeg", 413),
        (bomb.getvalue(), "image/png", 422),
    ]:
        result = client.post(API + "/media?purpose=photo", files={"file": ("aaa", payload, mime)})
        assert result.status_code == status
    assert (
        client.post(API + "/pets", json=pet_body(media_id="https://example.test")).status_code
        == 422
    )


def test_pet_crud_visibility_version_and_moderation(client: httpx.Client, db: Conn) -> None:
    account(client, 104)
    for changes in (
        {"breed": "maine-coon"},
        {"name": "@phone"},
        {"notes": "<img src=x>"},
        {"born": "2099-01-01"},
        {"breeding": "true"},
        {"owner_id": str(uuid4())},
    ):
        assert client.post(API + "/pets", json=pet_body(**changes)).status_code == 422
    private_id = pet(client, friendship=False)
    body = pet_body(media_id=upload(client))
    result = client.post(API + "/pets", json=body)
    item = result.json()["id"]
    assert result.json()["state"] == "pending"
    assert client.post(API + "/pets", json=body).json()["id"] == item
    assert client.post(API + "/pets", json=body | {"name": "Other"}).status_code == 409
    assert len(client.get(API + "/pets").json()) == 2
    url = API + "/pets/" + item
    body.pop("key")
    update = body | {"name": "Мира", "revision": 1}
    with other() as stranger, other() as mod:
        account(stranger, 105)
        assert stranger.get(url).status_code == stranger.delete(url).status_code == 404
        assert stranger.patch(url, json=update).status_code == 404
        assert stranger.get(API + "/staff/queue").status_code == 403
        staff(mod, db)
        assert [r["id"] for r in mod.get(API + "/staff/queue").json()] == [item]
        assert mod.get(API + "/pets/" + private_id).status_code == 404
        assert mod.get(API + "/staff/queue/" + item + "/image").status_code == 200
        approve(mod, item)
        assert mod.get(API + "/staff/queue/" + item + "/image").status_code == 404
        assert client.get(url).json()["state"] == "published"
        edited = client.patch(url, json=update)
        assert edited.json()["revision"] == 2 and edited.json()["state"] == "pending"
        assert client.patch(url, json=update).status_code == 409
        assert client.delete(url).status_code == 200
        assert client.get(url).status_code == 404


def test_export_delete_and_revocation(client: httpx.Client, db: Conn) -> None:
    uid = account(client, 106)
    img = upload(client)
    item = pet(client, media_id=img)
    assert client.put(
        API + "/me/preferences", json={"locale": "en", "notifications": True, "nearby_alerts": True}
    ).is_success
    exported = client.get(API + "/me/export")
    data = exported.json()["records"]
    assert data["pets"][0]["id"] == item and data["media"][0]["id"] == img
    assert "sealed" not in exported.text and "digest" not in exported.text
    assert client.post(API + "/me/deletion", json={"confirm": False}).status_code == 422
    with other() as second:
        assert account(second, 106) == uid
        assert client.post(API + "/me/deletion", json={"confirm": True}).status_code == 200
        assert second.get(API + "/pets").status_code == 401
        assert second.get(API + "/media/" + img).status_code == 401
    assert (
        one(
            db,
            "SELECT (SELECT count(*) FROM account)+(SELECT count(*) FROM identity)+(SELECT count(*) FROM publication)+(SELECT count(*) FROM media) AS n",
        )["n"]
        == 0
    )


def test_calendar_months() -> None:
    assert months(date(2024, 2, 29), date(2026, 2, 28)) == 23
    assert months(date(2024, 2, 29), date(2026, 3, 1)) == 24
    assert months(date(2024, 5, 15), date(2026, 5, 15)) == 24
