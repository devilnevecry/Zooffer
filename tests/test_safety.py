from io import BytesIO

import pytest
from fastapi import HTTPException
from PIL import Image
from test_identity import PET


@pytest.mark.parametrize(
    "change",
    [
        {"sex": "f"},
        {"breed": "cat_british"},
        {"owner": 1},
        {"months": 1},
        {"months": 49},
        {"lineage": ["a"]},
        {"lineage": None},
        {"intact": False},
        {"reviewed": False},
        {"breeding": False},
    ],
)
def test_pair_denials(change, monkeypatch):
    from api.pairs import compatible

    monkeypatch.setenv("BREEDING_APPROVAL", "v1")
    a = PET | {
        "owner": 1,
        "breeding": True,
        "sex": "f",
        "reviewed": True,
        "months": 36,
        "min_months": 24,
        "max_months": 48,
        "lineage": ["a"],
    }
    b = a | {"owner": 2, "sex": "m", "lineage": ["b"]}
    assert compatible(a, b, "breed")
    assert not compatible(a, b | change, "breed")


def test_media_restrictions():
    from api.pets import sanitize

    for typ in ["TIFF", "GIF", "BMP"]:
        buf = BytesIO()
        Image.new("RGB", (16, 16)).save(buf, typ)
        with pytest.raises(HTTPException) as err:
            sanitize(buf.getvalue())
        assert err.value.status_code == 422


def test_rate_and_private_pages(client):
    c = client()
    for _ in range(20):
        assert c.post("auth/web", json={}).status_code == 422
    assert c.post("auth/web", json={}).status_code == 429
    assert c.get("pets").status_code == 401
    result = c.get("http://testserver/app/feed", follow_redirects=False)
    assert result.status_code == 307 and "noindex" in result.headers["x-robots-tag"]
    assert c.get("staff").status_code == 401


def test_ownership_and_revocation(db, owner):
    a, b = owner("first"), owner("second")
    p = a.post("pets", json=PET).json()["id"]
    q = b.post("pets", json=PET).json()["id"]
    db.execute("update pets set reviewed=true")
    assert a.get("discovery?pet=" + q + "&goal=friend").status_code == 404
    assert a.post("pets", json=PET | {"reviewed": True}).status_code == 422
    assert (
        a.post(
            "entries",
            json={
                "kind": "post",
                "body": "Text",
                "url": "https://example.invalid",
                "area": "north",
            },
        ).status_code
        == 422
    )
    assert (
        a.post(
            "entries", json={"kind": "catalog", "body": "Text", "area": "north"}
        ).status_code
        == 403
    )
    assert a.post("billing/invoice").status_code == 403
    a.post(f"votes?pet={p}&target={q}&goal=friend&like=true")
    match = b.post(f"votes?pet={q}&target={p}&goal=friend&like=true").json()["match"]
    assert a.put(f"pets/{p}", json=PET | {"friendship": False}).status_code == 200
    assert b.get(f"matches/{match}").status_code == 404
    assert b.get("matches").json() == []
