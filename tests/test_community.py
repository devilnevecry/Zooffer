from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pyotp
import pytest


@pytest.fixture
def people(owner, db):
    from api.auth import seal

    a, b, x, m = map(owner, ["alpha", "beta", "charlie", "moderator"])
    otp = pyotp.random_base32()
    db.execute(
        "update accounts set staff='moderator',otp=%s where login='moderator'",
        (seal(otp.encode(), "otp"),),
    )
    assert m.get("staff").status_code == 403
    assert m.post("auth/mfa", json={"code": pyotp.TOTP(otp).now()}).status_code == 200
    assert m.get("staff").status_code == 200
    return a, b, x, m


def approve(m, eid, category="entry"):
    assert (
        m.post(
            f"staff/{category}/{eid}",
            json={"reason": "checked fixture", "approve": True},
        ).status_code
        == 200
    )


def publish(a, m, kind, **kwargs):
    eid = a.post(
        "entries", json=dict(kind=kind, area="center", body="Текст", **kwargs)
    ).json()["id"]
    approve(m, eid)
    return eid


def test_groups_and_reports(people, db):
    a, b, x, m = people
    group = publish(a, m, "group")
    assert (
        b.post(
            "entries",
            json={"kind": "post", "body": "Привет", "area": "north", "parent": group},
        ).status_code
        == 404
    )
    assert b.put(f"entries/{group}/join").status_code == 200
    post = publish(b, m, "post", parent=group)
    assert x.get("entries?parent=" + group).json() == []
    assert a.get("entries?parent=" + group).json()[0]["id"] == post
    assert x.put(f"entries/{post}/react").status_code == 404
    assert a.put(f"entries/{post}/react").status_code == 200
    comment = publish(a, m, "comment", parent=post)
    assert b.get("entries?parent=" + post).json()[0]["id"] == comment
    assert x.delete("entries/" + post).status_code == 404
    assert b.put("entries/" + post, json={"body": "Edited"}).status_code == 200
    assert not a.get("entries?parent=" + group).json()
    approve(m, post)
    assert a.post("reports/" + post, json={"body": "Spam"}).status_code == 200
    case = m.get("staff").json()[0]["id"]
    approve(m, case, "report")
    assert (
        db.execute("select from audit where action='report.approved'").fetchone()
        is not None
    )
    assert not a.get("entries?parent=" + group).json()
    assert b.delete("entries/" + post).status_code == 200


def test_area_and_capacity(people, db):
    a, b, x, m = people
    for s, area in [(b, "center"), (x, "north")]:
        assert s.put("me", json={"alerts": True, "area": area}).status_code == 200
    lost = publish(a, m, "lost")
    assert len(b.get("notices").json()) == 1 and not x.get("notices").json()
    assert (
        b.put(f"entries/{lost}/sighting", json={"body": "private"}).status_code == 200
    )
    assert a.get("requests").json()[0]["body"] == "private"
    assert x.get("requests").json() == []
    assert a.post(f"entries/{lost}/close").status_code == 200
    assert b.get("entries?kind=lost").json() == []
    story = publish(a, m, "story")
    db.execute("update entries set expires=now() where id=%s", (story,))
    assert not b.get("entries?kind=story").json()
    walk = publish(
        a,
        m,
        "walk",
        capacity=1,
        starts=(datetime.now(UTC) + timedelta(days=1)).isoformat(),
    )
    with ThreadPoolExecutor(2) as pool:
        assert sorted(
            pool.map(lambda s: s.put(f"entries/{walk}/join").status_code, [b, x])
        ) == [200, 409]
    service = publish(a, m, "service")
    with ThreadPoolExecutor(2) as pool:
        ids = list(
            pool.map(
                lambda _: b.put(
                    f"entries/{service}/request", json={"body": "time"}
                ).json()["id"],
                range(2),
            )
        )
    assert ids[0] == ids[1]
    path = "requests/" + ids[0] + "?state=accepted"
    assert x.post(path).status_code == 404 and a.post(path).status_code == 200
    assert b.get("requests").json()[0]["state"] == "accepted"


def test_booking_race(people):
    a, b, x, m = people
    service = publish(a, m, "service")
    body = {
        "body": "slot request",
        "slot": (datetime.now(UTC) + timedelta(days=2))
        .replace(second=0, microsecond=0)
        .isoformat(),
    }
    ids = [s.put(f"entries/{service}/request", json=body).json()["id"] for s in (b, x)]
    with ThreadPoolExecutor(2) as pool:
        assert sorted(
            pool.map(lambda i: a.post(f"requests/{i}?state=accepted").status_code, ids)
        ) == [200, 409]
    assert [r["state"] for r in a.get("requests").json()].count("accepted") == 1
