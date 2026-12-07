"""Limit on failed logins (FR-02)."""

import pytest
from fastapi.testclient import TestClient

from app.core import throttle
from app.main import app

EMAIL = "victim@university.edu"
PASSWORD = "password123"  # what the make_user fixture registers with


def attempt(client, password="wrong-password", email=EMAIL):
    return client.post("/api/auth/login", json={"email": email, "password": password})


@pytest.fixture
def clock(monkeypatch):
    """Controllable replacement for the throttle's monotonic clock."""
    now = [1000.0]
    monkeypatch.setattr(throttle.time, "monotonic", lambda: now[0])
    return now


def test_sixth_attempt_is_blocked_even_with_the_right_password(client, make_user):
    make_user(EMAIL)
    assert [attempt(client).status_code for _ in range(5)] == [401] * 5

    response = attempt(client, PASSWORD)

    assert response.status_code == 429
    assert isinstance(response.json()["detail"], str)
    assert int(response.headers["Retry-After"]) > 0


def test_unknown_email_is_limited_the_same_way(client):
    codes = [attempt(client, email="nobody@university.edu").status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_limit_expires_after_the_window(client, make_user, clock):
    make_user(EMAIL)
    for _ in range(5):
        attempt(client)
    clock[0] += throttle.WINDOW_SECONDS

    assert attempt(client, PASSWORD).status_code == 200


def test_success_clears_the_account_failures(client, make_user):
    make_user(EMAIL)
    for _ in range(4):
        attempt(client)
    assert attempt(client, PASSWORD).status_code == 200

    assert [attempt(client).status_code for _ in range(5)] == [401] * 5


def test_another_address_is_not_locked_out(client, make_user):
    make_user(EMAIL)
    for _ in range(6):
        attempt(client)

    elsewhere = TestClient(app, client=("203.0.113.7", 1234))

    assert attempt(elsewhere, PASSWORD).status_code == 200


def test_spraying_many_accounts_hits_the_address_limit(client):
    codes = [
        attempt(client, email=f"user{i}@university.edu").status_code
        for i in range(throttle.PER_IP + 1)
    ]
    assert codes == [401] * throttle.PER_IP + [429]


def test_successful_logins_do_not_use_up_the_address_limit(client, make_user):
    make_user(EMAIL)
    codes = {attempt(client, PASSWORD).status_code for _ in range(throttle.PER_IP + 5)}
    assert codes == {200}


def test_expired_keys_are_forgotten(clock):
    throttle.reserve("a@university.edu", "10.0.0.1")
    clock[0] += throttle.WINDOW_SECONDS
    throttle.reserve("b@university.edu", "10.0.0.2")

    assert ("a@university.edu", "10.0.0.1") not in throttle._attempts


def test_blocked_attempts_are_not_stored():
    for i in range(throttle.PER_IP + 100):
        throttle.reserve(f"user{i}@university.edu", "10.0.0.1")

    assert len(throttle._attempts) == throttle.PER_IP + 1
