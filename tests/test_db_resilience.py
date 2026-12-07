"""NFR-04 / availability: SQLite settings, 503 on a busy database, and a registration burst."""

import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.db.session import get_db
from app.main import app


def test_sqlite_file_uses_wal_and_busy_timeout(db_engine):
    with db_engine.connect() as conn:
        mode = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
        busy = conn.exec_driver_sql("PRAGMA busy_timeout").scalar()
        foreign_keys = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
    assert mode == "wal"
    assert busy == 10_000
    assert foreign_keys == 1


def _failing_db(error):
    def _raise():
        raise error
        yield  # pragma: no cover  (makes this a generator dependency like get_db)

    return _raise


def test_pool_timeout_returns_503_with_retry_after(client):
    app.dependency_overrides[get_db] = _failing_db(PoolTimeoutError("pool is full"))
    response = client.get("/api/events")
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "2"
    assert "try again" in response.json()["detail"]


def test_locked_database_returns_503(client):
    error = OperationalError("INSERT", {}, Exception("database is locked"))
    app.dependency_overrides[get_db] = _failing_db(error)
    response = client.get("/api/events")
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "2"


def test_other_database_errors_stay_500_without_details(client):
    error = OperationalError("SELECT", {}, Exception("no such table: secret_table"))
    app.dependency_overrides[get_db] = _failing_db(error)
    response = client.get("/api/events")
    assert response.status_code == 500
    assert "secret_table" not in response.text


def test_burst_of_registrations_never_fails_or_overbooks(
    client, make_user, make_organizer, create_event
):
    """60 simultaneous registrations for 40 places: 40 succeed, 20 see 'full', none is a 5xx."""
    event = create_event(make_organizer("org@newuu.uz"), capacity=40)
    students = [make_user(f"s{i}@newuu.uz") for i in range(60)]
    path = f"/api/events/{event['id']}/registration"

    with ThreadPoolExecutor(max_workers=60) as pool:
        codes = list(pool.map(lambda h: client.post(path, headers=h).status_code, students))

    assert Counter(codes) == {201: 40, 400: 20}
    assert client.get(f"/api/events/{event['id']}").json()["active_registrations"] == 40


def test_reads_stay_available_while_a_registration_holds_the_write_lock(
    client, make_user, make_organizer, create_event, db_engine
):
    """WAL: a reader is not blocked by an open write transaction."""
    event = create_event(make_organizer("org@newuu.uz"), capacity=5)
    make_user("s@newuu.uz")
    with db_engine.connect() as writer:
        writer.exec_driver_sql("BEGIN IMMEDIATE")
        writer.exec_driver_sql("UPDATE events SET updated_at = updated_at")
        started = time.perf_counter()
        response = client.get(f"/api/events/{event['id']}")
        elapsed = time.perf_counter() - started
        writer.rollback()
    assert response.status_code == 200
    assert elapsed < 1.0


def test_authentication_does_not_keep_a_database_connection_checked_out(
    client, make_user, db_session_factory
):
    """The user lookup must release its connection, or a burst can exhaust the pool."""
    from fastapi.security import HTTPAuthorizationCredentials

    from app.api.deps import get_optional_user

    token = make_user("s@newuu.uz")["Authorization"].split()[1]
    with db_session_factory() as db:
        user = get_optional_user(db, HTTPAuthorizationCredentials(scheme="Bearer", credentials=token))
        assert user is not None
        assert not db.in_transaction()
        assert user.email == "s@newuu.uz"  # still readable after the connection was released
