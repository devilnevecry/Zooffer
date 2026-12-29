"""Versioned empty-database bootstrap for v2 only, never upgrades v1 in place."""

from sqlalchemy import text, inspect
from .db import Base, engine
from . import main  # noqa: F401 - register every included module's metadata


def migrate():
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(924817211)"))
        existing = set(inspect(conn).get_table_names())
        if "schema_version" in existing:
            versions = (
                conn.execute(text("SELECT version FROM schema_version")).scalars().all()
            )
            if versions != [1]:
                raise RuntimeError("Unknown schema version")
            if existing - {"schema_version"} != set(Base.metadata.tables):
                raise RuntimeError(
                    "Schema differs from v2 revision 1, explicit migration required"
                )
            # A new column cannot silently be added by create_all on an existing database.
            inspector = inspect(conn)
            for name, table in Base.metadata.tables.items():
                if {c["name"] for c in inspector.get_columns(name)} != set(
                    table.columns.keys()
                ):
                    raise RuntimeError(f"Column mismatch in {name}")
            return
        if existing:
            raise RuntimeError(
                "Refusing migration over nonempty database. Use a NEW v2 database."
            )
        Base.metadata.create_all(conn)
        conn.execute(text("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO schema_version VALUES (1)"))


if __name__ == "__main__":
    migrate()
