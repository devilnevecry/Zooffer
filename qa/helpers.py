import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

import httpx
import pyotp
from zooffer.config import settings
from zooffer.db import Conn
from zooffer.security import vault

HOST = settings().origin
REG = {
    "city": "saratov",
    "district": "volzhskiy",
    "locale": "ru",
    "adult": True,
    "terms": True,
    "policy": settings().policy_version,
}
API = "/api/v1"


def launch(uid: int, age: int = 0) -> str:
    cfg = settings()
    assert cfg.mode == "test" and cfg.bot_token
    data = {
        "user": json.dumps({"id": uid, "first_name": "Test"}),
        "auth_date": str(int(time.time()) - age),
        "query_id": secrets.token_hex(8),
    }
    key = hmac.digest(b"WebAppData", cfg.bot_token.get_secret_value().encode(), "sha256")
    data["hash"] = hmac.new(
        key, "\n".join(f"{k}={v}" for k, v in sorted(data.items())).encode(), hashlib.sha256
    ).hexdigest()
    return urlencode(data)


def account(client: httpx.Client, uid: int, reg: dict[str, object] | None = None) -> str:
    res = client.post(
        API + "/auth/telegram", json={"init_data": launch(uid), "registration": reg or REG}
    )
    assert res.status_code == 200, res.text
    client.headers["x-csrf-token"] = res.json()["csrf"]
    return str(res.json()["user"]["id"])


def other() -> httpx.Client:
    return httpx.Client(
        base_url=HOST, timeout=15, headers={"origin": HOST, "x-zooffer": "1"}, trust_env=False
    )


def promote(db: Conn, uid: str, role: str = "moderator") -> str:
    secret = pyotp.random_base32()
    db.execute(
        "UPDATE account SET role=%s,mfa=%s,last_otp=-1 WHERE id=%s",
        (role, vault().encrypt(secret.encode()), uid),
    )
    return pyotp.TOTP(secret).now()


def staff(client: httpx.Client, db: Conn, sub: int = 100, role: str = "moderator") -> str:
    uid = account(client, sub)
    code = promote(db, uid, role)
    r = client.post(API + "/staff/mfa", json={"code": code})
    assert r.status_code == 200, r.text
    return uid


def email_proof(
    client: httpx.Client, link: bool = False, address: str | None = None
) -> dict[str, Any]:
    email = address or f"{uuid4()}@zooffer.test"
    challenge = client.post(API + "/auth/web/start", json={"email": email, "link": link})
    assert challenge.status_code == 200, challenge.text
    cid = challenge.json()["challenge"]
    path = Path(".local/test-mail") / f"{cid}.txt"
    code = path.read_text()
    path.unlink()
    return {"email": email, "code": code, "challenge": cid, "link": link}


def pet_body(**changes: Any) -> dict[str, Any]:
    return {
        "key": str(uuid4()),
        "name": "Руна",
        "born": "2023-02-15",
        "species": "dog",
        "sex": "female",
        "breed": "lab",
        "intact": True,
        "friendship": True,
        "breeding": False,
        "size": "large",
        "notes": "Любит долгие прогулки",
    } | changes


def pet(client: httpx.Client, **changes: Any) -> str:
    res = client.post(API + "/pets", json=pet_body(**changes))
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


def approve(mod: httpx.Client, item: str, revision: int = 1, approved: bool = True) -> None:
    res = mod.post(
        f"{API}/staff/queue/{item}/decide",
        json={"revision": revision, "approved": approved, "reason": "QA review"},
    )
    assert res.status_code == 200, res.text


def image_bytes() -> bytes:
    from io import BytesIO

    from PIL import Image

    img = Image.new("RGB", (36, 60), "navy")
    out = BytesIO()
    exif = Image.Exif()
    exif[270] = "TEST-PRIVATE-LOCATION"
    img.save(out, "JPEG", exif=exif)
    return out.getvalue()


def upload(client: httpx.Client, purpose: str = "photo") -> str:
    res = client.post(
        API + "/media",
        params={"purpose": purpose},
        files={"file": ("qa.jpg", image_bytes(), "image/jpeg")},
    )
    assert res.status_code == 201, res.text
    return str(res.json()["id"])
