import hashlib
import hmac
from functools import lru_cache

from cryptography.fernet import Fernet
from fastapi import HTTPException, Request

from .config import settings
from .db import Conn, Pool, one


def digest(scope: str, value: str) -> str:
    return hmac.digest(
        settings().signing_key.get_secret_value().encode(),
        (scope + "\0" + value).encode(),
        "sha256",
    ).hex()


@lru_cache
def vault() -> Fernet:
    return Fernet(settings().vault_key.get_secret_value())


def session_digest(request: Request) -> str:
    token = request.cookies.get(settings().cookie, "")
    return hashlib.sha256(token.encode()).hexdigest()


def consume(db: Conn, key: str, maximum: int, seconds: int) -> None:
    count = one(
        db,
        """INSERT INTO rate_bucket(key,hits,expires) VALUES(%s,1,now()+%s*interval '1 second')
        ON CONFLICT (key) DO UPDATE SET hits=CASE WHEN rate_bucket.expires<=now() THEN 1 ELSE rate_bucket.hits+1 END,
        expires=CASE WHEN rate_bucket.expires<=now() THEN excluded.expires ELSE rate_bucket.expires END
        RETURNING hits""",
        (digest("limit", key), seconds),
    )
    if count["hits"] > maximum:
        raise HTTPException(429, "rate_limited", headers={"Retry-After": str(seconds)})


def throttle(pool: Pool, key: str, maximum: int, seconds: int = 60) -> None:
    with pool.connection() as db:
        consume(db, key, maximum, seconds)
