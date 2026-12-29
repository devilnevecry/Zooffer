import hashlib
import hmac
import json
import os
import time
from io import BytesIO
from urllib.parse import urlencode

from PIL import Image

PET = {
    "name": "Альфа",
    "breed": "dog_corgi",
    "born": "2021-12-01",
    "sex": "m",
    "intact": True,
    "friendship": True,
    "breeding": False,
}


def signed(uid, delta=0):
    fields = {"auth_date": int(time.time()) + delta, "user": json.dumps({"id": uid})}
    key = hmac.digest(b"WebAppData", os.environ["BOT_TOKEN"].encode(), "sha256")
    fields["hash"] = hmac.new(
        key,
        "\n".join(f"{k}={v}" for k, v in sorted(fields.items())).encode(),
        hashlib.sha256,
    ).hexdigest()
    return urlencode(fields)


def test_telegram(client, owner):
    s = client()

    def enter(raw):
        return s.post(
            "auth/telegram",
            json={"raw": raw, "agree": True, "adult": True, "area": "center"},
        ).status_code

    data = signed(72)
    for bad in [
        data + "x",
        data + "&auth_date=0",
        signed(72, -301),
        signed(72, 60),
        "",
    ]:
        assert enter(bad) == 401
    assert enter(data) == 200
    assert enter(data) == 401
    a = owner("beta")
    link = signed(73)
    assert a.post("auth/link", json={"raw": link, "confirm": False}).status_code == 422
    assert a.post("auth/link", json={"raw": link, "confirm": True}).status_code == 200
    assert a.get("me").json()["linked"]
    assert s.get("me").json()["id"] != a.get("me").json()["id"]


def test_two_owners(owner, db):
    a, b = owner("alice"), owner("bravo")
    assert (
        a.post("pets", json=PET, headers={"origin": "https://example.org"}).status_code
        == 403
    )
    ident = a.post("pets", json=PET).json()["id"]
    pet = "pets/" + ident
    assert b.put(pet, json=PET).status_code == 404
    assert b.delete(pet).status_code == 404
    assert b.get("pets").json() == []
    assert a.put(pet, json=PET | {"name": "Бета"}).json()["name"] == "Бета"
    assert (
        a.post(
            pet + "/media?kind=photo",
            content=b"<svg/>",
            headers={"Content-Type": "application/octet-stream"},
        ).status_code
        == 422
    )
    assert a.post(pet + "/media?kind=photo", content=b"0" * 4000001).status_code == 413
    for kind in ["photo", "proof", "vault"]:
        buf = BytesIO()
        Image.new("RGB", (6, 6)).save(buf, "JPEG", exif=b"Exif\0\0sensitive")
        url = pet + "/media?kind=" + kind
        args = {
            "content": buf.getvalue(),
            "headers": {"Content-Type": "application/octet-stream"},
        }
        assert b.post(url, **args).status_code == 404
        f = "media/" + a.post(url, **args).json()["id"]
        assert b.get(f).status_code in [403, 404]
        assert b.delete(f).status_code == 404
        assert a.get(f).content.startswith(b"\xff\xd8")
        assert b"sensitive" not in a.get(f).content
    assert len(a.get("me/export").json()["files"]) == 3
    assert a.delete("me?confirm=DELETE").status_code == 200
    assert a.get("me").status_code == 401
    assert db.execute("select count(*) as n from media").fetchone()["n"] == 0
