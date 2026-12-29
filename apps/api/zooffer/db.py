import hashlib
from collections.abc import Iterator
from typing import Annotated, Any, LiteralString

import psycopg
from fastapi import Depends, Request
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import MIGRATIONS, settings

type Row = dict[str, Any]
type Conn = psycopg.Connection[Row]
type Pool = ConnectionPool[Conn]


def make_pool() -> Pool:
    return ConnectionPool[Conn](
        conninfo=settings().database_url.get_secret_value(),
        kwargs={
            "row_factory": dict_row,
            "connect_timeout": 4,
            "options": "-c timezone=UTC -c statement_timeout=8000 -c lock_timeout=4000",
        },
        min_size=1,
        max_size=16,
        timeout=4,
        open=False,
        check=ConnectionPool.check_connection,
    )


def transaction(request: Request) -> Iterator[Conn]:
    pool: Pool = request.app.state.pool
    with pool.connection() as db:
        yield db


type Params = tuple[object, ...]


def rows(db: Conn, query: LiteralString, args: Params = ()) -> list[Row]:
    return db.execute(query, args).fetchall()


def first(db: Conn, query: LiteralString, args: Params = ()) -> Row | None:
    return db.execute(query, args).fetchone()


def one(db: Conn, query: LiteralString, args: Params = ()) -> Row:
    row = first(db, query, args)
    if row is None:
        raise RuntimeError("missing result from required query")
    return row


Database = Annotated[Conn, Depends(transaction, scope="function")]


def checksums() -> dict[str, str]:
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(MIGRATIONS.glob("*.sql"))
    }


def installed(db: Conn) -> dict[str, str]:
    return {
        row["name"]: row["checksum"]
        for row in rows(db, "SELECT name,checksum FROM schema_history ORDER BY name")
    }


def migrate() -> None:
    with psycopg.connect(settings().database_url.get_secret_value(), row_factory=dict_row) as db:
        db.execute("SELECT pg_advisory_xact_lock(884310)")
        db.execute("""CREATE TABLE IF NOT EXISTS schema_history(
            name text PRIMARY KEY,checksum text NOT NULL,installed_at timestamptz NOT NULL DEFAULT now()
        )""")
        existing = installed(db)
        files = checksums()
        if list(existing.items()) != list(files.items())[: len(existing)]:
            raise RuntimeError("Migration history diverged. Do not edit applied files.")
        for name, checksum in files.items():
            if name not in existing:
                source = (MIGRATIONS / name).read_text()
                db.execute(source)
                db.execute(
                    "INSERT INTO schema_history(name,checksum) VALUES (%s,%s)", (name, checksum)
                )
                print("Applied", name)


if __name__ == "__main__":
    migrate()


def sql(*parts: LiteralString) -> LiteralString:
    """Compose static query fragments. All external values go in separate psycopg bindings."""
    return "".join(parts)
