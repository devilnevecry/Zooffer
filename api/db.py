import os
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, HTTPException
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

Row = dict[str, Any]
Conn = Connection[Row]
pool = ConnectionPool[Conn](
    os.environ["DATABASE_URL"],
    kwargs={"row_factory": dict_row},
    min_size=1,
    max_size=12,
    timeout=5,
    open=False,
)


def db() -> Iterator[Conn]:
    with pool.connection() as c:
        yield c


DB = Annotated[Conn, Depends(db, scope="function")]


def require(row: Row | None) -> Row:
    if row is None:
        raise HTTPException(404, "missing")
    return row


def migrate() -> None:
    import hashlib

    with pool.connection() as c:
        c.execute("select pg_advisory_xact_lock(192841)")
        c.execute(
            "create table if not exists migrations(name text primary key,digest text not null)"
        )
        for path in sorted(Path(__file__).with_name("sql").glob("*.sql")):
            script = path.read_text()
            digest = hashlib.sha256(script.encode()).hexdigest()
            old = c.execute(
                "select digest from migrations where name=%s", (path.name,)
            ).fetchone()
            if old:
                if digest != old["digest"]:
                    raise RuntimeError("Changed migration")
                continue
            c.execute(script)
            c.execute("insert into migrations values(%s,%s)", (path.name, digest))
