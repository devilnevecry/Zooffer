from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import httpx
from zooffer.db import Conn, one

from qa.helpers import API, account, approve, other, pet, pet_body, staff, upload

VOTES = API + "/votes"
MATCHES = API + "/matches"


def vote(source: str, target: str, goal: str = "friendship") -> dict[str, Any]:
    return {"source": source, "target": target, "goal": goal, "liked": True}


def pair(a: httpx.Client, b: httpx.Client, mod: httpx.Client, db: Conn) -> tuple[str, str]:
    account(a, 1)
    account(b, 2)
    staff(mod, db)
    source, target = pet(a), pet(b, name="Кай", sex="male")
    assert (
        a.get(API + "/discovery", params={"pet": source, "goal": "friendship"}).json()["cards"]
        == []
    )
    approve(mod, source)
    approve(mod, target)
    return source, target


def matched(a: httpx.Client, b: httpx.Client, source: str, target: str) -> str:
    assert a.post(VOTES, json=vote(source, target)).json() == {"match_id": None}
    res = b.post(VOTES, json=vote(target, source))
    assert res.is_success, res.text
    return str(res.json()["match_id"])


def test_reciprocal_votes_scoped_chat_block_and_report(client: httpx.Client, db: Conn) -> None:
    a = client
    with other() as b, other() as mod, other() as c:
        s, t = pair(a, b, mod, db)
        account(c, 3)
        res = a.get(API + "/discovery", params={"pet": s, "goal": "friendship"})
        assert res.status_code == 200, res.text
        card = res.json()["cards"][0]
        assert (
            card["id"] == t
            and "born" not in card
            and "owner_id" not in card
            and "district" not in card
        )
        assert a.get(f"{MATCHES}/{uuid4()}/messages").status_code == 404
        assert c.post(VOTES, json=vote(s, t)).status_code == 404
        assert a.post(VOTES, json=vote(s, s)).status_code == 404
        assert a.post(VOTES, json=vote(s, t, "breeding")).status_code == 404
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [
                pool.submit(x.post, VOTES, json=v) for x, v in [(a, vote(s, t)), (b, vote(t, s))]
            ]
            responses = [r.result() for r in results]
        assert all(r.is_success for r in responses), [r.text for r in responses]
        mid = one(db, "SELECT id,count(*) OVER() AS n FROM introduction")
        assert mid["n"] == 1
        item = str(mid["id"])
        assert a.post(VOTES, json=vote(s, t)).json()["match_id"] == item
        assert a.get(MATCHES).json()[0]["id"] == item
        assert c.get(MATCHES).json() == []
        url = f"{MATCHES}/{item}"
        msg = {"client_id": str(uuid4()), "body": "Привет!"}
        assert c.post(url + "/messages", json=msg).status_code == 404
        assert c.get(url + "/messages").status_code == 404
        assert c.post(url + "/block").status_code == 404
        sent = a.post(url + "/messages", json=msg).json()
        assert a.post(url + "/messages", json=msg).json() == sent
        assert a.post(url + "/messages", json=msg | {"body": "Changed"}).status_code == 409
        chat = b.get(url + "/messages").json()
        assert chat["match"]["unread"] == 1 and len(chat["messages"]) == 1
        assert b.post(url + "/read/" + sent["id"]).is_success
        assert b.get(MATCHES).json()[0]["unread"] == 0
        assert b.post(url + "/report/" + sent["id"], json={"reason": "QA abuse"}).is_success
        case = mod.get(API + "/staff/reports").json()[0]
        assert case["excerpt"] == msg["body"] and "sender" not in case
        resolve = API + "/staff/reports/" + case["id"] + "/resolve"
        outcome = {"outcome": "dismiss", "decision": "No violation"}
        assert c.post(resolve, json=outcome).status_code == 403
        assert mod.post(resolve, json=outcome).is_success
        assert mod.post(resolve, json=outcome).is_success
        assert (
            one(db, "SELECT count(*) AS n FROM staff_audit WHERE action='case.dismiss'")["n"] == 1
        )
        assert b.post(url + "/block").is_success
        for owner in (a, b):
            assert owner.get(url + "/messages").status_code == 404
            assert owner.post(url + "/messages", json=msg).status_code == 404
            assert owner.get(MATCHES).json() == []
        assert a.post(VOTES, json=vote(s, t)).status_code == 404
        block = b.get(API + "/blocks").json()[0]["id"]
        assert a.delete(API + "/blocks/" + block).status_code == 404
        assert b.delete(API + "/blocks/" + block).is_success
        assert a.get(url + "/messages").status_code == 404


def test_revision_withdrawal_and_vault(client: httpx.Client, db: Conn) -> None:
    a = client
    with other() as b, other() as mod:
        s, t = pair(a, b, mod, db)
        item = matched(a, b, s, t)
        url = f"{MATCHES}/{item}"
        media = upload(a, "vault")
        photo = upload(a)
        assert (
            a.post(url + "/shares", json={"consent": False, "media_id": media}).status_code == 422
        )
        assert a.post(url + "/shares", json={"consent": True, "media_id": photo}).status_code == 404
        response = a.post(url + "/shares", json={"consent": True, "media_id": media})
        path = url + "/shares/" + response.json()["id"]
        assert b.get(path).status_code == 200 and b.delete(path).status_code == 404
        assert mod.get(path).status_code == 404
        assert b.get(API + "/media/" + media).status_code == 404
        assert a.delete(path).is_success
        assert b.get(path).status_code == 404
        res = a.post(url + "/shares", json={"consent": True, "media_id": media})
        renewed = url + "/shares/" + res.json()["id"]
        edit = pet_body(friendship=False, revision=1)
        edit.pop("key")
        assert a.patch(API + "/pets/" + s, json=edit).is_success
        assert b.get(renewed).status_code == 404
        assert b.get(url + "/messages").status_code == 404
        assert one(db, "SELECT count(*) AS n FROM vote")["n"] == 0


def rule(version: str = "qa1") -> dict[str, Any]:
    return {
        "version": version,
        "breed": "lab",
        "min_months": 18,
        "max_months": 120,
        "required_checks": ["QA evidence"],
        "approval": "Synthetic only",
        "expires": (datetime.now(UTC) + timedelta(days=90)).isoformat(),
    }


def verify_pet(owner: httpx.Client, item: str, reviewer: httpx.Client, ref: str) -> str:
    pet_data = owner.get(f"{API}/pets/{item}").json()
    proof = {
        "revision": pet_data["revision"],
        "policy": pet_data["policy"],
        "consent": True,
        "media_id": upload(owner, "proof"),
    }
    res = owner.post(f"{API}/pets/{item}/proofs", json=proof)
    assert res.is_success, res.text
    proof_id = res.json()["proof_id"]
    path = f"{API}/staff/proofs/{proof_id}"
    assert reviewer.get(path + "/image").is_success
    assert owner.get(path + "/image").status_code == 403
    verdict = {
        "approved": True,
        "reason": "QA evidence",
        "expires": (datetime.now(UTC) + timedelta(days=30)).isoformat(),
        "checks": ["QA evidence"],
        "lineage_ids": [],
    }
    assert reviewer.post(path + "/decide", json=verdict).status_code == 422
    verdict["lineage_ids"] = [ref]
    response = reviewer.post(path + "/decide", json=verdict)
    assert response.is_success, response.text
    assert reviewer.get(path + "/image").status_code == 404
    return str(proof_id)


def test_versioned_evidence_and_exclusions(client: httpx.Client, db: Conn) -> None:
    a = client
    with other() as b, other() as mod, other() as admin, other() as reviewer:
        account(a, 10)
        account(b, 11)
        staff(mod, db, 12)
        staff(admin, db, 13, "admin")
        staff(reviewer, db, 14, "reviewer")
        s = pet(a, breeding=True)
        target = pet(b, sex="male", breeding=True)
        cat = pet(b, breed="siamese", species="cat", breeding=True)
        young = pet(b, born=datetime.now(UTC).date().isoformat(), breeding=True, intact=False)
        for item in (s, target, cat, young):
            approve(mod, item)
        assert a.post(VOTES, json=vote(s, cat)).status_code == 404
        data = vote(s, target, "breeding")
        assert a.post(VOTES, json=data).status_code == 404
        assert mod.post(API + "/staff/rules", json=rule()).status_code == 403
        assert admin.post(API + "/staff/rules", json=rule()).is_success
        assert {"age", "reproductive_status", "proof"} <= set(
            b.get(f"{API}/pets/{young}").json()["exclusions"]
        )
        assert a.post(VOTES, json=data).status_code == 404
        verify_pet(a, s, reviewer, "Line-1")
        assert a.post(VOTES, json=data).status_code == 404
        verify_pet(b, target, reviewer, "line-1")
        assert a.post(VOTES, json=data).status_code == 404
        proof = verify_pet(b, target, reviewer, "line-2")
        assert a.post(VOTES, json=data).json()["match_id"] is None
        r = b.post(VOTES, json=vote(target, s, "breeding"))
        url = f"{MATCHES}/{r.json()['match_id']}/messages"
        assert a.get(url).is_success
        db.execute("UPDATE proof SET expires=now()-interval '1 hour' WHERE id=%s", (proof,))
        assert a.get(url).status_code == 404
        assert a.post(VOTES, json=data).status_code == 404
        assert admin.post(API + "/staff/rules", json=rule("qa2")).is_success
        assert "proof" in a.get(f"{API}/pets/{s}").json()["exclusions"]


def test_close_and_cross_species_filter(client: httpx.Client, db: Conn) -> None:
    with other() as b, other() as mod:
        s, t = pair(client, b, mod, db)
        url = f"{MATCHES}/{matched(client, b, s, t)}"
        assert client.post(url + "/close").is_success
        assert client.get(url + "/messages").status_code == 404
        assert b.post(VOTES, json=vote(t, s)).json()["match_id"] is None
