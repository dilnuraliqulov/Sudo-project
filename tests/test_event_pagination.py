"""Pagination of GET /api/events: {items, total, limit, offset}, bounded page size."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import insert, select, text

from app.models import Event, EventStatus, User


def _seed(db_session_factory, organizer_email: str, titles: list[str], **fields) -> None:
    """Bulk-inserts published events starting 1, 2, 3... hours from now, in list order."""
    now = datetime.now(UTC)
    with db_session_factory() as db:
        organizer_id = db.scalar(select(User.id).where(User.email == organizer_email))
        db.execute(
            insert(Event),
            [
                {
                    "organizer_id": organizer_id,
                    "title": title,
                    "description": "Pagination test",
                    "category": fields.get("category", "academic"),
                    "starts_at": now + timedelta(hours=1 + i),
                    "location": "UCA220",
                    "capacity": None,
                    "status": EventStatus.PUBLISHED,
                    "created_at": now,
                    "updated_at": now,
                }
                for i, title in enumerate(titles)
            ],
        )
        db.commit()


@pytest.fixture
def org(make_organizer):
    make_organizer("org@uni.edu")
    return "org@uni.edu"


def _page(client, **params) -> dict:
    response = client.get("/api/events", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_first_page_defaults_to_20_items_with_total(client, db_session_factory, org):
    _seed(db_session_factory, org, [f"Event {i:02}" for i in range(25)])

    page = _page(client)

    assert page["total"] == 25
    assert page["limit"] == 20
    assert page["offset"] == 0
    assert [e["title"] for e in page["items"]] == [f"Event {i:02}" for i in range(20)]


def test_limit_and_offset_walk_the_list_without_gaps_or_overlap(
    client, db_session_factory, org
):
    titles = [f"Event {i:02}" for i in range(7)]
    _seed(db_session_factory, org, titles)

    seen = []
    for offset in (0, 3, 6):
        page = _page(client, limit=3, offset=offset)
        assert page["total"] == 7
        seen += [e["title"] for e in page["items"]]

    assert seen == titles


def test_offset_past_the_end_returns_no_items_but_keeps_total(client, db_session_factory, org):
    _seed(db_session_factory, org, ["Only one"])

    page = _page(client, offset=50)

    assert page["items"] == []
    assert page["total"] == 1


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
def test_out_of_range_page_parameters_are_rejected(client, params):
    assert client.get("/api/events", params=params).status_code == 422


def test_total_counts_only_events_matching_the_filters(client, db_session_factory, org):
    _seed(db_session_factory, org, ["Chess night", "Chess cup", "Movie night"])
    _seed(db_session_factory, org, ["Chess run"], category="sports")

    page = _page(client, q="chess", category="academic", limit=1)

    assert page["total"] == 2
    assert [e["title"] for e in page["items"]] == ["Chess night"]


def test_large_event_table_does_not_crash(client, db_session_factory, org):
    # SQLite rejects queries with more than 32,766 bound values; the old list put every
    # event id into one IN (...) clause and returned 500 beyond that.
    _seed(db_session_factory, org, [f"Event {i}" for i in range(33_000)])

    page = _page(client)

    assert page["total"] == 33_000
    assert len(page["items"]) == 20


def test_page_query_uses_an_index_instead_of_sorting_every_event(db_session_factory):
    with db_session_factory() as db:
        plan = db.execute(
            text(
                "EXPLAIN QUERY PLAN SELECT id FROM events "
                "WHERE status = 'published' AND starts_at > '2026-01-01' "
                "ORDER BY starts_at, id LIMIT 20"
            )
        ).all()

    details = " ".join(row[-1] for row in plan)
    assert "TEMP B-TREE" not in details, details


@pytest.mark.parametrize(
    ("query", "title"),
    [
        ("встреча", "Встреча студентов"),
        ("ВСТРЕЧА", "Встреча студентов"),
        ("ёлка", "Ёлка и Новый год"),
        ("özbek", "Özbek Milliy Taomlar"),
    ],
)
def test_search_ignores_case_for_non_ascii_titles(client, db_session_factory, org, query, title):
    # Search now runs on the server, so it must match the browser's Unicode-aware lowercasing.
    _seed(db_session_factory, org, ["Встреча студентов", "Ёлка и Новый год", "Özbek Milliy Taomlar"])

    assert [e["title"] for e in _page(client, q=query)["items"]] == [title]


def test_startup_adds_the_list_index_to_an_existing_database(db_engine):
    # create_all skips tables that already exist, so a database created before v0.5.0
    # would never get the new index without this step.
    from sqlalchemy import inspect

    from app.db.session import create_missing_indexes

    with db_engine.begin() as connection:
        connection.execute(text("DROP INDEX ix_events_status_starts_at_id"))

    create_missing_indexes(db_engine)
    create_missing_indexes(db_engine)  # safe to run on every startup

    names = {index["name"] for index in inspect(db_engine).get_indexes("events")}
    assert "ix_events_status_starts_at_id" in names
