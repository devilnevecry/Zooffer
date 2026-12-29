from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from test_identity import PET


def test_match(owner, db):
    a, b, x = map(owner, ["alpha", "bravo", "other"])
    p = a.post("pets", json=PET).json()["id"]
    q = b.post("pets", json=PET).json()["id"]

    def like(s, i, j):
        r = s.post(f"votes?pet={i}&target={j}&goal=friend&like=true")
        return r.status_code

    assert like(a, p, q) == 404
    db.execute("update pets set reviewed=true")
    assert a.get(f"discovery?pet={p}&goal=friend").json()["items"][0]["id"] == q
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(like, *args) for args in [(a, p, q), (b, q, p)]]
        assert [j.result() for j in jobs] == [200, 200]
    assert like(a, p, q) == 200
    rooms = a.get("matches").json()
    assert len(rooms) == 1
    url = "matches/" + rooms[0]["id"]
    msg = {"nonce": str(uuid4()), "body": "Привет"}
    assert x.post(url, json=msg).status_code == 404
    for _ in range(2):
        assert a.post(url, json=msg).status_code == 200
    assert len(b.get(url).json()) == 1
    assert b.post("block/" + p).status_code == 200
    assert b.get(url).status_code == 404
    assert a.post(url, json=msg).status_code == 404
    assert like(a, p, q) == 404


def test_welfare(owner, db, monkeypatch):
    a, b = owner("alpha"), owner("bravo")
    p = a.post("pets", json=PET | {"breeding": True}).json()["id"]
    q = b.post("pets", json=PET | {"breeding": True, "sex": "f"}).json()["id"]
    db.execute("update pets set reviewed=true")

    def vote():
        return a.post(f"votes?pet={p}&target={q}&goal=breed&like=true").status_code

    assert vote() == 404
    monkeypatch.setenv("BREEDING_APPROVAL", "v1")
    assert vote() == 404
    db.execute(
        "insert into policies values('fixture','dog_corgi',1,999,'synthetic',now()+interval '1 day',true)"
    )
    db.execute(
        """insert into media(pet,kind,encrypted,state,revision,lineage,expires) select id,'proof','x','approved','fixture',array['shared'],now()+interval '1 hour' from pets"""
    )
    assert vote() == 404
    db.execute("update media set lineage=array['different'] where pet=%s", (p,))
    assert vote() == 200
    db.execute("update media set expires=now()")
    assert vote() == 404


def test_unblock_scope(owner):
    a, b = owner("alpha"), owner("bravo")
    pet = b.post("pets", json=PET).json()["id"]
    assert a.post("block/" + pet).status_code == 200
    item = a.get("blocks").json()[0]
    assert "target" not in item
    assert b.delete("blocks/" + item["id"]).status_code == 404
    assert a.delete("blocks/" + item["id"]).status_code == 200
    assert not a.get("blocks").json()
