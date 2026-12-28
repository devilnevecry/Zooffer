from __future__ import annotations

import hmac

from fastapi import APIRouter, Header, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from redis.asyncio import Redis
from sqlalchemy import text

from zooffer.api.deps import DbSession
from zooffer.config import settings
from zooffer.core.logging import get_logger

router = APIRouter(tags=["system"])
logger = get_logger("zooffer.health")


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(db: DbSession, response: Response) -> dict[str, str]:
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("readiness_db_check_failed")
        response.status_code = 503
        return {"status": "unavailable", "database": "down"}
    if settings.is_production:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
        try:
            await client.ping()
        except Exception:
            logger.warning("readiness_redis_check_failed")
            response.status_code = 503
            return {"status": "unavailable", "database": "up", "redis": "down"}
        finally:
            await client.aclose()
    return {"status": "ok", "database": "up"}


@router.get("/metrics")
async def metrics(authorization: str | None = Header(default=None)) -> Response:
    expected = f"Bearer {settings.metrics_token}"
    if not settings.metrics_token or not hmac.compare_digest(
        (authorization or "").encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="unauthorized")
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
