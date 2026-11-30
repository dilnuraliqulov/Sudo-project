"""Add to calendar: GET /api/events/{event_id}/calendar.ics and the iCalendar builder."""

from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

from app.models import EventStatus
from app.services.calendar import build_event_calendar


def unfold(text: str) -> str:
    """RFC 5545 unfolding: a CRLF followed by a space continues the previous line."""
    return text.replace("\r\n ", "")


def prop(text: str, name: str) -> str:
    for line in unfold(text).split("\r\n"):
        if line.startswith(f"{name}:"):
            return line[len(name) + 1 :]
    raise AssertionError(f"{name} not found in calendar")


def _url(event_id: int) -> str:
    return f"/api/events/{event_id}/calendar.ics"


def _event(**overrides) -> SimpleNamespace:
    values = {
        "id": 7,
        "title": "Python Workshop",
        "description": "Intro to FastAPI",
        "location": "UCA220",
        "starts_at": datetime(2099, 6, 10, 9, 0, tzinfo=UTC),
        "status": EventStatus.PUBLISHED,
        "updated_at": datetime(2099, 6, 1, 12, 0, tzinfo=UTC),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


NOW = datetime(2099, 1, 1, tzinfo=UTC)
EVENT_URL = "https://campus.example/events/7"


# --- endpoint -------------------------------------------------------------------------------


def test_published_event_downloads_as_calendar_file(client, make_organizer, create_event):
    organizer = make_organizer("org@uni.uz")
    event = create_event(organizer)

    response = client.get(_url(event["id"]))  # anonymous

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/calendar; charset=utf-8"
    assert (
        response.headers["content-disposition"]
        == f'attachment; filename="campusly-event-{event["id"]}.ics"'
    )
    body = response.text
    assert body.startswith("BEGIN:VCALENDAR\r\n")
    assert body.endswith("END:VCALENDAR\r\n")
    assert "\n" not in body.replace("\r\n", "")
    assert prop(body, "UID") == f"event-{event['id']}@campusly"
    assert prop(body, "SUMMARY") == "Python Workshop"
    assert prop(body, "LOCATION") == "UCA220"
    assert prop(body, "STATUS") == "CONFIRMED"
    start = datetime.strptime(prop(body, "DTSTART"), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    end = datetime.strptime(prop(body, "DTEND"), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    assert end - start == timedelta(hours=1)
    assert start == datetime.fromisoformat(event["starts_at"]).replace(microsecond=0)


def test_draft_calendar_is_hidden_except_from_its_organizer(
    client, make_organizer, make_user, create_event
):
    organizer = make_organizer("org@uni.uz")
    draft = create_event(organizer, publish=False)
    student = make_user("student@uni.uz")

    anonymous = client.get(_url(draft["id"]))
    assert anonymous.status_code == 404
    assert anonymous.json() == {"detail": "Event not found"}
    assert client.get(_url(draft["id"]), headers=student).status_code == 404
    assert client.get(_url(draft["id"]), headers=organizer).status_code == 200


def test_missing_event_calendar_is_404(client):
    response = client.get(_url(999999))
    assert response.status_code == 404
    assert response.json() == {"detail": "Event not found"}


def test_cancelled_event_calendar_is_marked_cancelled(client, make_organizer, create_event):
    organizer = make_organizer("org@uni.uz")
    event = create_event(organizer)
    cancelled = client.post(f"/api/events/{event['id']}/cancel", headers=organizer)
    assert cancelled.status_code == 200, cancelled.text

    response = client.get(_url(event["id"]))

    assert response.status_code == 200
    assert prop(response.text, "STATUS") == "CANCELLED"


def test_calendar_links_back_to_the_event_page(client, make_organizer, create_event):
    organizer = make_organizer("org@uni.uz")
    event = create_event(organizer)

    response = client.get(
        _url(event["id"]), headers={"Host": "campus.example", "X-Forwarded-Proto": "https"}
    )

    assert response.status_code == 200
    assert f"https://campus.example/events/{event['id']}" in unfold(response.text)


# --- builder --------------------------------------------------------------------------------


def test_text_is_escaped():
    event = _event(
        title="Talk, Q&A; part 1", description="Line 1\r\nLine 2\rLine 3 \\ end"
    )

    text = build_event_calendar(event, EVENT_URL, NOW)

    assert prop(text, "SUMMARY") == r"Talk\, Q&A\; part 1"
    assert prop(text, "DESCRIPTION").startswith(r"Line 1\nLine 2\nLine 3 \\ end\n\n")
    assert "\r" not in text.replace("\r\n", "")


def test_long_non_ascii_lines_fold_without_splitting_characters():
    phrase = "Oʻzbekiston talabalari uchun tadbir — Ўзбек 🎉"
    event = _event(description=f"{phrase} " * 10)

    body = build_event_calendar(event, EVENT_URL, NOW)

    for line in body.split("\r\n"):
        assert len(line.encode("utf-8")) <= 75, line
    assert phrase in unfold(body)


def test_start_is_converted_to_utc():
    tashkent = timezone(timedelta(hours=5))
    event = _event(starts_at=datetime(2099, 1, 1, 2, 0, tzinfo=tashkent))

    text = build_event_calendar(event, EVENT_URL, NOW)

    assert prop(text, "DTSTART") == "20981231T210000Z"
    assert prop(text, "DTEND") == "20981231T220000Z"


def test_edits_keep_uid_and_raise_sequence():
    original = _event()
    edited = _event(updated_at=original.updated_at + timedelta(minutes=1))

    before = build_event_calendar(original, EVENT_URL, NOW)
    after = build_event_calendar(edited, EVENT_URL, NOW)

    assert prop(before, "UID") == prop(after, "UID") == "event-7@campusly"
    assert int(prop(after, "SEQUENCE")) > int(prop(before, "SEQUENCE"))
