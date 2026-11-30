"""Add to calendar: one event as an iCalendar (RFC 5545) file."""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.db.types import utcnow
from app.models import Event, EventStatus, User
from app.services import events as event_service

# Events have no end time, so calendar entries get a fixed length.
CALENDAR_EVENT_DURATION = timedelta(hours=1)

_MAX_LINE_OCTETS = 75


def event_calendar(db: Session, event_id: int, user: User | None, site_url: str) -> str:
    """Same visibility as the event page: drafts are 404 for everyone but their organizer."""
    event = event_service.get_visible_event(db, event_id, user)
    return build_event_calendar(event, f"{site_url}/events/{event.id}", utcnow())


def build_event_calendar(event: Event, event_url: str, now: datetime) -> str:
    status = "CANCELLED" if event.status == EventStatus.CANCELLED else "CONFIRMED"
    description = f"{event.description}\n\n{event_url}"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Campusly//Event Manager//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:event-{event.id}@campusly",
        f"DTSTAMP:{_format_time(now)}",
        f"DTSTART:{_format_time(event.starts_at)}",
        f"DTEND:{_format_time(event.starts_at + CALENDAR_EVENT_DURATION)}",
        # Grows with every edit, so calendar apps replace the entry instead of ignoring it.
        f"SEQUENCE:{int(event.updated_at.timestamp())}",
        f"SUMMARY:{_escape_text(event.title)}",
        f"LOCATION:{_escape_text(event.location)}",
        f"DESCRIPTION:{_escape_text(description)}",
        f"URL:{event_url}",
        f"STATUS:{status}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "".join(f"{_fold(line)}\r\n" for line in lines)


def _format_time(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _escape_text(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return value.replace("\n", "\\n")


def _fold(line: str) -> str:
    """Splits a line into chunks of at most 75 UTF-8 octets, never inside a character."""
    chunks: list[str] = []
    current = ""
    limit = _MAX_LINE_OCTETS
    for char in line:
        if len((current + char).encode("utf-8")) > limit:
            chunks.append(current)
            current = ""
            limit = _MAX_LINE_OCTETS - 1  # continuation lines start with a space
        current += char
    chunks.append(current)
    return "\r\n ".join(chunks)
