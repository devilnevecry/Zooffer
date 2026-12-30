from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from zooffer.db import Conn, one
from zooffer.maps import fetch_tile, fixture_tile, in_bounds

from qa.helpers import API, REG, account, approve, other, staff, upload


def starts(hours: int) -> str:
    return (datetime.now(UTC) + timedelta(hours=hours)).isoformat()


def fields() -> dict[str, str]:
    return {
        "key": str(uuid4()),
        "title": "У фонтана",
        "body": "Рядом с главным входом в парк",
        "district": "volzhskiy",
    }


def prefs(client: httpx.Client) -> None:
    assert client.put(
        API + "/me/preferences", json={"locale": "ru", "notifications": True, "nearby_alerts": True}
    ).is_success


def test_walk_last_seat(client: httpx.Client, db: Conn) -> None:
    account(client, 1)
    with other() as b, other() as c, other() as mod:
        account(b, 2)
        account(c, 3)
        prefs(b)
        prefs(c)
        staff(mod, db)
        data = fields() | {"starts": starts(10), "capacity": 2, "public_place": True}
        for invalid in (
            {"public_place": False},
            {"starts": starts(-1)},
            {"capacity": 1},
            {"lat": 51.222},
            {"district": "unknown"},
        ):
            assert client.post(API + "/walks", json=data | invalid).status_code == 422
        item = client.post(API + "/walks", json=data).json()["id"]
        path = API + "/walks/" + item + "/rsvp"
        local = API + "/local/" + item
        assert b.put(path, json={"enabled": True}).status_code == 404
        approve(mod, item)
        assert client.put(path, json={"enabled": False}).status_code == 409
        with ThreadPoolExecutor(2) as pool:
            result = list(
                pool.map(lambda who: who.put(path, json={"enabled": True}).status_code, (b, c))
            )
        assert sorted(result) == [200, 409]
        winner, loser = (b, c) if result[0] == 200 else (c, b)
        assert winner.put(path, json={"enabled": True}).json()["participants"] == 2
        assert winner.put(path, json={"enabled": False}).json()["participants"] == 1
        assert loser.put(path, json={"enabled": True}).json()["going"]
        assert loser.post(local + "/close", json={}).status_code == 404
        assert client.post(local + "/close", json={}).is_success
        assert loser.get(API + "/notifications").json()[0]["kind"] == "walk_cancelled"
        assert loser.get(local).status_code == 404
        assert client.get(local).json()["outcome"] == "cancelled"
        assert loser.put(path, json={"enabled": True}).status_code == 404


def test_lost_scopes_alerts_sightings_erasure(client: httpx.Client, db: Conn) -> None:
    account(client, 1)
    prefs(client)
    with other() as b, other() as c, other() as mod, other() as guest:
        account(b, 2)
        account(c, 3, REG | {"district": "kirovskiy"})
        prefs(b)
        prefs(c)
        staff(mod, db)
        report = fields() | {
            "species": "cat",
            "starts": starts(-2),
            "lost_kind": "missing",
            "alerts": True,
            "shared": True,
            "media_id": upload(client),
        }
        for bad in ({"body": "51.515151, 56.2234"}, {"starts": starts(1)}, {"longitude": 0}):
            assert client.post(API + "/lost", json=report | bad).status_code == 422
        item = client.post(API + "/lost", json=report).json()["id"]
        assert client.post(API + "/lost", json=report).json()["id"] == item
        assert client.post(API + "/lost", json=report | {"key": str(uuid4())}).status_code == 409
        path = "/lost/" + item
        local = API + "/local/" + item
        sightings = API + path + "/sightings"
        assert guest.get(path).status_code == 410
        assert guest.get(path + "/photo").status_code == 404
        assert b.get(local + "/image").status_code == 404
        assert b.get(API + "/notifications").json() == []
        approve(mod, item)
        page = guest.get(path)
        assert (
            page.status_code == 200
            and "Волжский" in page.text
            and "noindex" in page.headers["x-robots-tag"]
        )
        assert str(report["media_id"]) not in page.text
        assert b.get(local + "/image").is_success
        assert guest.get(path + "/photo").is_success
        assert b.get(API + "/notifications").json()[0]["target"] == item
        assert c.get(API + "/notifications").json() == mod.get(API + "/notifications").json() == []
        data = {
            "body": "У синего киоска",
            "key": str(uuid4()),
            "district": "volzhskiy",
            "seen_at": starts(-1),
        }
        assert client.post(sightings, json=data).status_code == 422
        assert b.post(sightings, json=data | {"seen_at": starts(-3)}).status_code == 422
        entry = b.post(sightings, json=data).json()["id"]
        assert b.post(sightings, json=data).json()["id"] == entry
        assert b.get(sightings).status_code == c.get(sightings).status_code == 404
        assert guest.get(sightings).status_code == 401
        assert client.get(sightings).json()[0]["body"] == data["body"]
        assert data["body"] not in guest.get(path).text
        assert (
            data["body"].encode()
            not in one(db, "SELECT sealed FROM sighting WHERE id=%s", (entry,))["sealed"]
        )
        assert client.get(API + "/notifications").json()[0]["kind"] == "sighting"
        assert b.post(local + "/close", json={}).status_code == 404
        assert client.post(local + "/close", json={"home": True}).is_success
        assert client.get(local).json()["outcome"] == "home"
        assert guest.get(path).status_code == 410
        assert guest.get(path + "/photo").status_code == 404
        assert b.get(local).status_code == 404 and b.get(API + "/notifications").json() == []
        assert one(db, "SELECT count(*) n FROM sighting")["n"] == 0


def test_lost_expiry_and_district_map(client: httpx.Client, db: Conn) -> None:
    account(client, 1)
    with other() as b, other() as mod:
        account(b, 2)
        staff(mod, db)
        for shared in (False, True):
            report = fields() | {
                "species": "dog",
                "starts": starts(-2),
                "lost_kind": "found",
                "alerts": False,
                "shared": shared,
            }
            item = client.post(API + "/lost", json=report).json()["id"]
            approve(mod, item)
            assert b.get("/lost/" + item).is_success is shared
            assert b.get(API + "/local?kind=lost").json()[0]["id"] == item
            db.execute("UPDATE local_item SET ends=now()-interval '1 second' WHERE id=%s", (item,))
            assert b.get("/lost/" + item).status_code == 410
            assert b.get(API + "/local/" + item).status_code == 404
        item = client.post(API + "/places", json=fields() | {"kind": "hazard"}).json()["id"]
        approve(mod, item)
        assert len(b.get(API + "/local").json()) == 1
        assert b.get(API + "/local?district=kirovskiy").json() == []
        assert b.post(
            API + "/local/" + item + "/flag", json={"action": "block", "reason": ""}
        ).is_success
        assert b.get(API + "/local").json() == []
        assert b.get(API + "/map/source").json()["fixture"]
        assert b.get(API + "/map/tiles/10/642/340.png").content == fixture_tile()
        assert b.get(API + "/map/tiles/12/0/0.png").status_code == 404


def test_provider_gateway() -> None:
    assert in_bounds(10, 642, 340, 51.533, 46.034)
    assert not in_bounds(15, 642, 340, 51.533, 46.034)
    template = "https://maps.example.test/v1/{z}/{x}/{y}.png"

    def send(req: httpx.Request) -> httpx.Response:
        assert str(req.url) == "https://maps.example.test/v1/10/642/340.png"
        assert "cookie" not in req.headers and "authorization" not in req.headers
        return response

    with httpx.Client(transport=httpx.MockTransport(send)) as client:
        png = {"content-type": "image/png"}
        response = httpx.Response(200, headers=png, content=fixture_tile())
        assert fetch_tile(client, template, 10, 642, 340) == fixture_tile()
        for bad in (
            httpx.Response(307, headers={"Location": "http://127.0.0.1"}),
            httpx.Response(200, text="Oops"),
            httpx.Response(200, headers=png, content=b"x" * 512001),
            httpx.Response(200, headers=png, content=b"invalid"),
        ):
            response = bad
            with pytest.raises(HTTPException) as failure:
                fetch_tile(client, template, 10, 642, 340)
            assert failure.value.status_code == 503


def test_search_update_and_consent(client: httpx.Client, db: Conn) -> None:
    account(client, 1)
    with other() as b, other() as mod:
        account(b, 2)
        prefs(b)
        staff(mod, db)
        body = fields() | {
            "species": "cat",
            "starts": starts(-2),
            "lost_kind": "missing",
            "alerts": True,
            "shared": True,
        }
        item = client.post(API + "/lost", json=body).json()["id"]
        path = "/lost/" + item
        edit = {"body": body["body"], "revision": 1, "shared": False}
        end = client.get(API + "/local/" + item).json()["ends"]
        approve(mod, item)
        assert b.get(path).status_code == 200
        assert b.patch(API + path, json=edit).status_code == 404
        assert client.patch(API + path, json=edit).is_success
        assert b.get(path).status_code == 410
        assert b.get(API + "/local/" + item).is_success
        assert client.patch(API + path, json=edit).status_code == 409
        assert client.patch(
            API + path, json=edit | {"body": "Кошка с ошейником", "revision": 2, "shared": True}
        ).is_success
        assert b.get(API + "/local/" + item).status_code == 404
        approve(mod, item, 3)
        assert "с ошейником" in b.get(path).text
        assert b.get(API + "/local/" + item).json()["ends"] == end
        assert b.get(API + "/notifications").json() == []


def test_frozen_provider_config() -> None:
    from pydantic import ValidationError
    from zooffer.config import Settings, settings

    params = settings().model_dump() | {"tile_quota": 200, "tile_attribution": "operator"}
    template = "https://tiles.example.test/{z}/{x}/{y}.png"
    assert Settings.model_validate(params | {"tile_url": template}).tile_url == template
    for invalid in (
        "127.0.0.1",
        "localhost",
        "169.254.169.254",
        "guest@foo.bar",
        "portal.internal",
        "portal.localhost",
        "provider.test:8181",
        "example.test/../root",
    ):
        with pytest.raises(ValidationError):
            Settings.model_validate(
                params | {"tile_url": template.replace("tiles.example.test", invalid)}
            )
