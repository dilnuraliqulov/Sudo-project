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

def create_db_engine(url: str) -> Engine:
    """Builds the engine; a SQLite file gets WAL, a busy timeout and foreign keys.

    WAL lets readers run while a registration holds the write lock. SQLite still allows one
    writer at a time, so the busy timeout makes a waiting writer queue instead of failing at
    once. Pool sizing and timeouts bound how long any request can wait (see the 503 handlers in
    app.main).
    """
    is_sqlite = url.startswith("sqlite")
    in_memory = is_sqlite and url in ("sqlite://", "sqlite:///:memory:")
    kwargs: dict = {}
    if is_sqlite:
        kwargs["connect_args"] = {
            "check_same_thread": False,
            "timeout": settings.db_busy_timeout_ms / 1000,
        }
    if not in_memory:  # an in-memory database uses a single-connection pool that takes no sizing
        kwargs |= {
            "pool_size": settings.db_pool_size,
            "max_overflow": settings.db_max_overflow,
            "pool_timeout": settings.db_pool_timeout,
        }
    engine = create_engine(url, **kwargs)

    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _configure_sqlite(dbapi_connection, _record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            if not in_memory:
                cursor.execute("PRAGMA synchronous=NORMAL")
                cursor.execute(f"PRAGMA busy_timeout={int(settings.db_busy_timeout_ms)}")
            cursor.close()

        if not in_memory:
            # WAL is stored in the database file, so it is switched on once, here, and not on
            # every new connection: changing the mode needs a lock, and connections opened
            # during a burst of registrations would each wait for it.
            with engine.connect() as connection:
                connection.exec_driver_sql("PRAGMA journal_mode=WAL")

    return engine


engine = create_db_engine(settings.database_url)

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
