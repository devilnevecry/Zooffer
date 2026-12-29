"""Integration tests against the real social routes and core auth."""

import os
from datetime import datetime, timezone, timedelta

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", "sqlite:///./social_test.db")
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.db import Base, get_db
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.auth import User, AuthSession, digest
from app.core import Block
from app.social import router
import pytest


@pytest.fixture
def api():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def fk(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")

    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        users = []
        for name, role in [
            ("Alice", "user"),
            ("Bob", "user"),
            ("Mod", "admin"),
            ("Carol", "user"),
        ]:
            u = User(name=name, city="Saratov", role=role)
            db.add(u)
            db.flush()
            db.add(
                AuthSession(
                    digest=digest("test-" + name),
                    user_id=u.id,
                    expires_at=datetime.now(timezone.utc) + timedelta(days=1),
                    mfa_until=datetime.now(timezone.utc) + timedelta(minutes=15)
                    if role == "admin"
                    else None,
                )
            )
            users.append(u.id)
        db.commit()
    app = FastAPI()
    app.include_router(router)

    def localdb():
        with SessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = localdb
    with TestClient(app) as client:
        yield client, users, SessionLocal
    engine.dispose()


def h(name):
    return {"Authorization": "Bearer test-" + name}


def call(c, method, path, user="Alice", **kwargs):
    return c.request(method, "/api/community" + path, headers=h(user), **kwargs)


def approve(c, e):
    r = call(
        c,
        "PATCH",
        f"/admin/review/{e['kind']}/{e['id']}",
        "Mod",
        json={"status": "approved", "reason": "Verified fixture"},
    )
    assert r.status_code == 200, r.text


def create(c, path, data, user="Alice"):
    r = call(c, "POST", path, user, json=data)
    assert r.status_code == 201, r.text
    return r.json()


def items(c, path, user="Alice"):
    r = call(c, "GET", path, user)
    assert r.status_code == 200, r.text
    return r.json()["items"]


def test_moderated_feed_and_block(api):
    c, ids, SessionLocal = api
    e = create(c, "/feed", {"body": "Hello", "city": "Saratov"})
    assert items(c, "/feed", "Bob") == []
    assert items(c, "/feed")[0]["id"] == e["id"]
    assert (
        call(
            c,
            "PATCH",
            f"/admin/review/post/{e['id']}",
            "Bob",
            json={"status": "approved", "reason": "Not admin"},
        ).status_code
        == 403
    )
    approve(c, e)
    assert items(c, "/feed", "Bob")[0]["id"] == e["id"]
    for _ in range(2):
        assert call(
            c, "PUT", f"/feed/{e['id']}/reaction", "Bob", json={"active": True}
        ).json() == {"active": True}
    assert items(c, "/feed")[0]["likes"] == 1
    assert (
        call(
            c, "PUT", f"/feed/{e['id']}/bookmark", "Bob", json={"active": True}
        ).status_code
        == 200
    )
    assert len(items(c, "/bookmarks", "Bob")) == 1
    create(c, f"/feed/{e['id']}/comments", {"body": "Nice"}, "Bob")
    assert len(items(c, f"/feed/{e['id']}/comments")) == 1
    with SessionLocal() as db:
        db.add(Block(blocker_id=ids[0], blocked_id=ids[1]))
        db.commit()
    assert items(c, "/feed", "Bob") == []
    assert call(c, "GET", f"/feed/{e['id']}/comments", "Bob").status_code == 404


def test_group_membership_and_review(api):
    c, _, _ = api
    g = create(c, "/groups", {"name": "City pets", "city": "Saratov", "kind": "city"})
    approve(c, g)
    path = f"/groups/{g['id']}"
    assert call(c, "GET", path + "/messages", "Bob").status_code == 403
    assert (
        call(c, "PUT", path + "/membership", "Bob", json={"active": True}).status_code
        == 200
    )
    create(c, path + "/messages", {"body": "Meet other owners"}, "Bob")
    assert items(c, path + "/messages")[0]["body"] == "Meet other owners"
    assert (
        call(c, "PUT", path + "/membership", "Bob", json={"active": False}).status_code
        == 200
    )
    assert call(c, "GET", path + "/messages", "Bob").status_code == 403


def test_coarse_lost_sighting_owner_privacy(api):
    c, _, _ = api
    lost = create(
        c,
        "/lost",
        {
            "title": "Lost cat",
            "description": "Help",
            "city": "Saratov",
            "district": "North",
            "pet_name": "Pasha",
            "lat": 51.51234567,
            "lon": 46.01234567,
        },
    )
    approve(c, lost)
    l = items(c, "/lost", "Bob")[0]
    assert (l["lat"], l["lon"]) == (51.51, 46.01)
    path = f"/lost/{lost['id']}"
    create(
        c,
        path + "/sightings",
        {"description": "Seen", "district": "North", "lat": 51.516, "lon": 46.054},
        "Bob",
    )
    assert items(c, path + "/sightings")[0]["description"] == "Seen"
    assert call(c, "GET", path + "/sightings", "Carol").status_code == 404
    assert call(c, "PATCH", path, "Bob", json={"status": "resolved"}).status_code == 404
    assert (
        call(c, "PATCH", path, json={"status": "resolved"}).json()["status"]
        == "resolved"
    )
    assert (
        call(
            c,
            "POST",
            path + "/sightings",
            "Bob",
            json={"description": "Late", "district": "North"},
        ).status_code
        == 409
    )


def test_walk_directory_reports(api):
    c, _, _ = api
    t = datetime.now(timezone.utc) + timedelta(minutes=5)
    w = create(
        c,
        "/walks",
        {
            "title": "Park",
            "city": "Saratov",
            "district": "North",
            "starts_at": t.isoformat(),
            "ends_at": (t + timedelta(hours=2)).isoformat(),
        },
    )
    approve(c, w)
    assert (
        call(
            c, "PUT", f"/walks/{w['id']}/join", "Bob", json={"active": True}
        ).status_code
        == 200
    )
    assert call(c, "DELETE", f"/walks/{w['id']}", "Bob").status_code == 404
    assert call(c, "DELETE", f"/walks/{w['id']}").status_code == 204
    shop = create(
        c,
        "/directory",
        {
            "kind": "shop",
            "title": "Store",
            "description": "Catalog",
            "city": "Saratov",
            "district": "North",
        },
    )
    approve(c, shop)
    p = {
        "kind": "product",
        "title": "Food",
        "description": "Catalog",
        "city": "Saratov",
        "district": "North",
        "parent_id": shop["id"],
    }
    assert call(c, "POST", "/directory", "Bob", json=p).status_code == 403
    prod = create(c, "/directory", p)
    approve(c, prod)
    assert len(items(c, "/directory?kind=product", "Bob")) == 1
    assert (
        call(
            c, "POST", f"/directory/{prod['id']}/inquiries", "Bob", json={"body": "Buy"}
        ).status_code
        == 503
    )
    payload = {"kind": "product", "target_id": prod["id"], "reason": "Fixture spam"}
    assert call(c, "POST", "/reports", "Bob", json=payload).status_code == 201
    assert call(c, "POST", "/reports", "Bob", json=payload).status_code == 409
    assert any(x["id"] == prod["id"] for x in items(c, "/admin/review", "Mod"))
    assert (
        call(
            c,
            "PATCH",
            f"/admin/review/product/{prod['id']}",
            "Mod",
            json={"status": "rejected", "reason": "Fixture confirmed"},
        ).status_code
        == 200
    )
    assert items(c, "/directory?kind=product", "Bob") == []


def test_photo_review_edit_delete_and_disabled(api):
    c, ids, SessionLocal = api
    from PIL import Image
    from io import BytesIO
    from app.social import export_user

    e = create(c, "/feed", {"body": "Photo post", "city": "Saratov"})
    path = f"/entries/{e['id']}"
    assert (
        call(
            c,
            "POST",
            path + "/photo",
            "Bob",
            files={"file": ("fake.png", b"bad", "image/png")},
        ).status_code
        == 404
    )
    assert (
        call(
            c, "POST", path + "/photo", files={"file": ("bad.png", b"bad", "image/png")}
        ).status_code
        == 422
    )
    src = BytesIO()
    Image.new("RGB", (64, 64), "red").save(src, "PNG")
    r = call(
        c,
        "POST",
        path + "/photo",
        files={"file": ("good.png", src.getvalue(), "image/png")},
    )
    assert r.status_code == 200, r.text
    assert call(c, "GET", path + "/photo", "Bob").status_code == 404
    approve(c, e)
    r = call(c, "GET", path + "/photo", "Bob")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert Image.open(BytesIO(r.content)).format == "JPEG"
    assert call(c, "PATCH", path, "Bob", json={"body": "Not mine"}).status_code == 404
    assert (
        call(c, "PATCH", path, json={"body": "Revised"}).json()["moderation_status"]
        == "pending"
    )
    assert call(c, "GET", path + "/photo", "Bob").status_code == 404
    approve(c, e)
    with SessionLocal() as db:
        assert export_user(db, ids[0])["entries"][0]["body"] == "Revised"
        owner = db.get(User, ids[0])
        owner.disabled = True
        db.commit()
    assert items(c, "/feed", "Bob") == []
    with SessionLocal() as db:
        owner = db.get(User, ids[0])
        owner.disabled = False
        db.commit()
    assert call(c, "DELETE", path, "Bob").status_code == 404
    assert call(c, "DELETE", path).status_code == 204
    assert call(c, "GET", path + "/photo", "Bob").status_code == 404


def test_cursor_through_hidden_entries(api):
    c, _, _ = api
    e = create(c, "/feed", {"body": "Old approved", "city": "Saratov"})
    approve(c, e)
    create(c, "/feed", {"body": "New pending", "city": "Saratov"})
    r = call(c, "GET", "/feed?limit=1", "Bob").json()
    assert not r["items"] and r["next_before"] is not None
    assert (
        items(c, f"/feed?limit=1&before={r['next_before']}", "Bob")[0]["body"]
        == "Old approved"
    )
