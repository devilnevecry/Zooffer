import os
import secrets
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient

if (
    os.getenv("MODE") != "test"
    or urlparse(os.environ["DATABASE_URL"]).path != "/zooffer_test"
):
    raise RuntimeError("Use scripts/test with a disposable DB")
os.environ.update(
    MEDIA_KEY=secrets.token_hex(32),
    BOT_TOKEN=secrets.token_hex(),
    WEBHOOK_SECRET=secrets.token_hex(),
)


@pytest.fixture(scope="session")
def server():
    from api.main import app

    with TestClient(app) as session:
        yield session


@pytest.fixture(autouse=True)
def clean(server):
    from api.main import limits, pool

    limits.clear()
    with pool.connection() as c:
        c.execute("truncate accounts,policies,used_auth cascade")


@pytest.fixture
def client(server):
    from api.main import app

    def make():
        return TestClient(
            app,
            base_url="http://testserver/api/v1/",
            headers={"Origin": os.environ["ORIGIN"], "X-Zooffer": "1"},
        )

    return make


@pytest.fixture
def owner(client):
    def create(name):
        session = client()
        assert (
            session.post(
                "auth/web",
                json={
                    "login": name,
                    "password": "fixture passphrase",
                    "signup": True,
                    "agree": True,
                    "adult": True,
                    "area": "center",
                },
            ).status_code
            == 200
        )
        return session

    return create


@pytest.fixture
def db():
    from api.db import pool

    with pool.connection() as c:
        c.autocommit = True
        yield c
        c.autocommit = False
