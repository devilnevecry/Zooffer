import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

APP_ENV = os.getenv("APP_ENV", "production")
URL = os.getenv("DATABASE_URL", "")
if not URL:
    raise RuntimeError("DATABASE_URL required")
if URL.startswith("sqlite") and APP_ENV != "test":
    raise RuntimeError("SQLite is allowed only for tests")
engine = create_engine(
    URL,
    pool_pre_ping=True,
    **(
        {"connect_args": {"check_same_thread": False}}
        if URL.startswith("sqlite")
        else {}
    ),
)
if URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def fk(dbapi_conn, record):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")


class Base(DeclarativeBase):
    pass


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as session:
        try:
            yield session
        except BaseException:
            session.rollback()
            raise
