import os
import subprocess
import sys
import time
from collections.abc import Iterator

import httpx
import psycopg
import pytest
from psycopg.rows import dict_row
from zooffer.config import settings
from zooffer.db import Conn

cfg = settings()
URL = cfg.origin
DSN = cfg.database_url.get_secret_value()


def require_test() -> None:
    if (
        cfg.mode != "test"
        or not DSN.endswith("@127.0.0.1:55432/zooffer_test")
        or URL != "http://127.0.0.1:3100"
        or os.environ.get("ZOO_ENV_FILE") != ".local/test.env"
    ):
        raise RuntimeError("Refusing to run outside isolated local test DB")


@pytest.fixture(scope="session")
def server() -> Iterator[None]:
    require_test()
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "zooffer.main:app",
            "--port",
            "3100",
            "--no-access-log",
            "--log-level",
            "warning",
            "--no-proxy-headers",
        ]
    )
    try:
        with httpx.Client(base_url=URL, trust_env=False) as api:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("Test server stopped")
                try:
                    if api.get("/ready").is_success:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Test server readiness failed")
        yield
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture
def db() -> Iterator[Conn]:
    require_test()
    with psycopg.connect(DSN, row_factory=dict_row, autocommit=True) as conn:
        reset(conn)
        yield conn


def reset(conn: Conn) -> None:
    require_test()
    if conn.info.dbname != "zooffer_test":
        raise RuntimeError("not a QA database")
    conn.execute(
        "TRUNCATE account,rate_bucket,telegram_replay,email_challenge,staff_audit,welfare_policy CASCADE"
    )


if __name__ == "__main__":
    require_test()
    with psycopg.connect(DSN, row_factory=dict_row, autocommit=True) as connection:
        reset(connection)


@pytest.fixture
def client(server: None, db: Conn) -> Iterator[httpx.Client]:
    with httpx.Client(
        base_url=URL, timeout=15, headers={"origin": URL, "x-zooffer": "1"}, trust_env=False
    ) as api:
        yield api
