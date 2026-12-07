import sqlite3
from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.base import Base


def _unicode_lower(value: str | None) -> str | None:
    return value.lower() if isinstance(value, str) else value


@event.listens_for(Engine, "connect")
def _register_unicode_lower(dbapi_connection, _record) -> None:
    """SQLite's built-in lower() only folds ASCII, so "встреча" wouldn't match "Встреча".

    Overriding it on every SQLite connection makes case-insensitive title search
    (`icontains`, which compiles to lower(...) LIKE lower(...)) work for all languages.
    PostgreSQL's lower() already handles Unicode.
    """
    if isinstance(dbapi_connection, sqlite3.Connection):
        dbapi_connection.create_function("lower", 1, _unicode_lower, deterministic=True)

_is_sqlite = settings.database_url.startswith("sqlite")

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


def create_missing_indexes(bind: Engine) -> None:
    """Adds indexes declared on the models but missing from existing tables.

    `create_all` skips tables that already exist, so a database created by an older version
    never gets indexes added later. Adding an index changes no data and is safe to repeat.
    """
    for table in Base.metadata.sorted_tables:
        for index in table.indexes:
            index.create(bind=bind, checkfirst=True)
