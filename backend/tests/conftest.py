# ruff: noqa: E402  # test environment must be set before importing application modules
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Test configuration must be set before importing application modules.
os.environ["ENVIRONMENT"] = "test"
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://zooffer:zooffer_dev_password@localhost:5432/zooffer_test"
)
# This suite truncates every model table: never allow production/remote databases.
_db = urlparse(os.environ["DATABASE_URL"])
if _db.scheme != "postgresql+asyncpg" or _db.hostname not in {"localhost", "127.0.0.1", "::1"}:
    raise RuntimeError("QA requires a loopback PostgreSQL database")
if not _db.path.endswith("_test"):
    raise RuntimeError("QA database name must end in _test")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/15")
_redis = urlparse(os.environ["REDIS_URL"])
if _redis.scheme not in {"redis", "rediss"} or _redis.hostname not in {
    "localhost",
    "127.0.0.1",
    "::1",
}:
    raise RuntimeError("QA requires loopback Redis")
# Do not inherit production integrations or media directories even accidentally.
_qa_media = tempfile.TemporaryDirectory(prefix="zooffer-test-media-")
os.environ["MEDIA_BACKEND"] = "local"
os.environ["MEDIA_LOCAL_PATH"] = _qa_media.name
os.environ["MEDIA_PUBLIC_BASE_URL"] = "http://testserver"
os.environ["MEDIA_CDN_BASE_URL"] = ""
os.environ["EMAIL_BACKEND"] = "console"
os.environ["SENTRY_DSN"] = ""
os.environ["ENABLE_TELEGRAM"] = "false"
os.environ["TELEGRAM_STARS_ENABLED"] = "false"
os.environ["CRYPTO_PAYMENT_ENABLED"] = "false"

os.environ["SESSION_SECRET"] = "test-session-secret-0123456789abcdef0123456789abcdef"
os.environ["SECRET_PEPPER"] = "test-pepper-0123456789abcdef0123456789abcdef"
os.environ["COOKIE_SECURE"] = "false"
os.environ["PAYMENT_PROVIDER"] = "fake"
os.environ["TELEGRAM_BOT_TOKEN"] = "123456:TEST_TOKEN_FOR_UNIT_TESTS_ONLY"
os.environ["TELEGRAM_BOT_USERNAME"] = "zooffer_test_bot"
os.environ["TELEGRAM_WEBHOOK_SECRET"] = "test-webhook-secret-0123456789"
os.environ["HIBP_ENABLED"] = "false"

import pytest
import pytest_asyncio
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from alembic import command
from zooffer.config import settings
from zooffer.core.rate_limit import limiter
from zooffer.db.base import Base
from zooffer.db.session import get_db
from zooffer.main import app

BACKEND_DIR = Path(__file__).resolve().parent.parent
BOT_DIR = BACKEND_DIR.parent / "bot"
if str(BOT_DIR) not in sys.path:
    sys.path.insert(0, str(BOT_DIR))


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session", autouse=True)
def migrate_database() -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(config, "head")


@pytest_asyncio.fixture
async def engine():
    test_engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    yield test_engine
    await test_engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def clean_database(migrate_database: None, engine) -> None:
    table_names = [f'"{table.name}"' for table in Base.metadata.sorted_tables]
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {', '.join(table_names)} RESTART IDENTITY CASCADE"))
    limiter.clear_local()
    yield


@pytest_asyncio.fixture
async def db(engine):
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(engine) -> AsyncClient:
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        yield http_client
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def registered_client(client: AsyncClient) -> AsyncClient:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "owner@example.com",
            "password": "Correct horse battery staple",
            "first_name": "Анна",
            "last_name": "Петрова",
            "accepted_terms": True,
            "accepted_privacy": True,
            "confirm_adult": True,
        },
    )
    assert response.status_code == 201, response.text
    csrf = response.json()["csrf_token"]
    client.headers["X-CSRF-Token"] = csrf
    return client
