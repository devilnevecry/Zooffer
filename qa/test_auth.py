from uuid import uuid4

import httpx
import psycopg
import pytest
from zooffer.db import Conn, one

from qa.helpers import API, REG, account, email_proof, launch, other, promote


def test_signature_age_duplicate_and_replay(client: httpx.Client, db: Conn) -> None:
    signed = launch(2)
    for raw in (
        signed + "7",
        launch(2, 400),
        launch(2, -600),
        signed + "&user=a",
        signed + "&%75ser=a",
        signed + "&u=%z2",
        launch(-1),
    ):
        r = client.post(API + "/auth/telegram", json={"init_data": raw, "registration": REG})
        assert r.status_code == 401
    assert one(db, "SELECT count(*) AS n FROM account")["n"] == 0
    for reg in (
        None,
        REG | {"adult": False},
        REG | {"terms": False},
        REG | {"policy": "old"},
        REG | {"role": "admin"},
    ):
        assert (
            client.post(
                API + "/auth/telegram", json={"init_data": launch(2), "registration": reg}
            ).status_code
            == 422
        )
    assert (
        client.post(
            API + "/auth/telegram", json={"init_data": signed, "registration": REG}
        ).status_code
        == 200
    )
    with other() as attacker:
        reordered = "&".join(reversed(signed.split("&")))
        assert (
            attacker.post(API + "/auth/telegram", json={"init_data": reordered}).status_code == 401
        )
        assert account(attacker, 3) != client.get(API + "/session").json()["user"]["id"]
    assert one(db, "SELECT count(*) AS n FROM account")["n"] == 2


def test_otp_limit_and_replay(client: httpx.Client) -> None:
    assert (
        client.post(API + "/auth/web/start", json={"email": "example@example.com"}).status_code
        == 422
    )
    data = email_proof(client)
    for _ in range(5):
        bad = "99999999" if data["code"] != "99999999" else "88888888"
        assert client.post(API + "/auth/web", json=data | {"code": bad}).status_code == 401
    assert client.post(API + "/auth/web", json=data | {"registration": REG}).status_code == 401
    success = email_proof(client)
    res = client.post(API + "/auth/web", json=success | {"registration": REG})
    assert res.status_code == 200 and "HttpOnly" in res.headers["set-cookie"]
    with other() as second:
        assert second.post(API + "/auth/web", json=success).status_code == 401


def test_link_requires_both_proofs(client: httpx.Client) -> None:
    assert (
        client.post(
            API + "/auth/web/start", json={"email": "a@zooffer.test", "link": True}
        ).status_code
        == 401
    )
    uid = account(client, 20)
    body = email_proof(client, True)
    assert client.post(API + "/auth/web", json=body | {"link": False}).status_code == 401
    with other() as stranger:
        account(stranger, 21)
        assert stranger.post(API + "/auth/web", json=body).status_code == 401
        result = client.post(API + "/auth/web", json=body)
        assert result.status_code == 200
        assert result.json()["user"]["providers"] == ["email", "telegram"]
        conflict = stranger.post(
            API + "/auth/telegram", json={"init_data": launch(20), "link": True}
        )
        assert conflict.status_code == 409
    with other() as fresh:
        res = fresh.post(API + "/auth/web", json=email_proof(fresh, address=body["email"]))
        assert res.json()["user"]["id"] == uid


def test_csrf_rotation_and_revoke(client: httpx.Client) -> None:
    uid = account(client, 30)
    original = client.cookies.get("zooffer")
    for hdr in [{"origin": "https://elsewhere.test"}, {"x-csrf-token": "wrong"}, {"x-zooffer": ""}]:
        assert client.post(API + "/logout", headers=hdr).status_code == 403
    refreshed = client.post(API + "/session/refresh")
    assert refreshed.status_code == 200
    client.headers["x-csrf-token"] = refreshed.json()["csrf"]
    assert client.cookies.get("zooffer") != original
    with other() as second:
        assert (
            second.get(API + "/session", headers={"cookie": f"zooffer={original}"}).json()["user"]
            is None
        )
        assert account(second, 30) == uid
        assert client.post(API + "/logout?everywhere=true").status_code == 200
        assert second.get(API + "/session").json()["user"] is None


def test_totp_replay_role_and_immutable_audit(client: httpx.Client, db: Conn) -> None:
    uid = account(client, 40)
    assert client.get(API + "/staff/audit").status_code == 403
    assert client.get("/staff").status_code == 404
    code = promote(db, uid, "admin")
    assert client.get(API + "/staff/audit").status_code == 403
    assert client.post(API + "/staff/mfa", json={"code": code}).status_code == 200
    assert client.post(API + "/staff/mfa", json={"code": code}).status_code == 403
    history = client.get(API + "/staff/audit").json()
    assert [r["action"] for r in history] == ["mfa.denied", "mfa.accepted"]
    with pytest.raises(psycopg.errors.RaiseException):
        db.execute("DELETE FROM staff_audit")
    db.execute("UPDATE web_session SET mfa_at=now()-interval '11 min'")
    assert client.get(API + "/staff/audit").status_code == 403


def test_login_rate_control(client: httpx.Client) -> None:
    address = f"{uuid4()}@zooffer.test"
    for _ in range(4):
        email_proof(client, address=address)
    response = client.post(API + "/auth/web/start", json={"email": address})
    assert response.status_code == 429
    assert response.headers["retry-after"] == "600"
