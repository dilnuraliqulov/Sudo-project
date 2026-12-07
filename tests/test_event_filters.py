"""Date range filters on GET /api/events (starts_after / starts_before)."""

from datetime import UTC, datetime, timedelta, timezone


def future(days: int) -> datetime:
    return datetime.now(UTC) + timedelta(days=days)


def _publish(client, headers, title: str, days: int) -> dict:
    body = {
        "title": title,
        "description": "Filter test",
        "category": "academic",
        "starts_at": future(days).isoformat(),
        "location": "UCA220",
    }
    created = client.post("/api/events", json=body, headers=headers)
    assert created.status_code == 201, created.text
    published = client.post(f"/api/events/{created.json()['id']}/publish", headers=headers)
    assert published.status_code == 200, published.text
    return published.json()


def _titles(response) -> list[str]:
    assert response.status_code == 200, response.text
    return [event["title"] for event in response.json()["items"]]


def test_no_range_returns_all_upcoming_events(client, make_organizer):
    org = make_organizer("org@uni.edu")
    for title, days in [("Soon", 2), ("Later", 10), ("Much later", 30)]:
        _publish(client, org, title, days)

    assert _titles(client.get("/api/events")) == ["Soon", "Later", "Much later"]


def test_starts_after_and_starts_before_narrow_the_list(client, make_organizer):
    org = make_organizer("org@uni.edu")
    for title, days in [("Soon", 2), ("Later", 10), ("Much later", 30)]:
        _publish(client, org, title, days)

    after = client.get("/api/events", params={"starts_after": future(5).isoformat()})
    assert _titles(after) == ["Later", "Much later"]

    before = client.get("/api/events", params={"starts_before": future(5).isoformat()})
    assert _titles(before) == ["Soon"]

    window = client.get(
        "/api/events",
        params={"starts_after": future(5).isoformat(), "starts_before": future(20).isoformat()},
    )
    assert _titles(window) == ["Later"]


def test_range_is_half_open(client, make_organizer):
    org = make_organizer("org@uni.edu")
    starts_at = _publish(client, org, "Edge", 10)["starts_at"]

    assert _titles(client.get("/api/events", params={"starts_after": starts_at})) == ["Edge"]
    assert _titles(client.get("/api/events", params={"starts_before": starts_at})) == []


def test_range_accepts_non_utc_offsets(client, make_organizer):
    org = make_organizer("org@uni.edu")
    _publish(client, org, "Later", 10)
    tashkent = timezone(timedelta(hours=5))

    in_5_days = future(5).astimezone(tashkent).isoformat()  # e.g. ...T15:00:00+05:00
    in_20_days = future(20).astimezone(tashkent).isoformat()
    assert _titles(client.get("/api/events", params={"starts_after": in_5_days})) == ["Later"]
    assert _titles(client.get("/api/events", params={"starts_after": in_20_days})) == []


def test_range_combines_with_search_and_category(client, make_organizer):
    org = make_organizer("org@uni.edu")
    _publish(client, org, "Python Workshop", 10)
    _publish(client, org, "Chess Night", 10)

    response = client.get(
        "/api/events",
        params={"q": "python", "category": "academic", "starts_after": future(5).isoformat()},
    )
    assert _titles(response) == ["Python Workshop"]


def test_reversed_range_is_rejected(client):
    response = client.get(
        "/api/events",
        params={"starts_after": future(10).isoformat(), "starts_before": future(5).isoformat()},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "starts_after must be earlier than starts_before"


def test_naive_datetime_is_rejected(client):
    naive = future(5).replace(tzinfo=None).isoformat()
    response = client.get("/api/events", params={"starts_after": naive})
    assert response.status_code == 422
