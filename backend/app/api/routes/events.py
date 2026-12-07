from fastapi import APIRouter, Query, Request, Response, status
from pydantic import AwareDatetime

from app.api.deps import DbSession, OptionalUser, Organizer
from app.models import EventCategory
from app.schemas import EventCreate, EventDetail, EventPage, EventUpdate, ParticipantList
from app.services import calendar as calendar_service
from app.services import events as event_service
from app.services import registrations as registration_service

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=EventPage)
def list_events(
    db: DbSession,
    q: str | None = Query(default=None, max_length=200, description="Title search"),
    category: EventCategory | None = None,
    starts_after: AwareDatetime | None = Query(
        default=None, description="Only events starting at or after this time (ISO 8601)"
    ),
    starts_before: AwareDatetime | None = Query(
        default=None, description="Only events starting before this time (ISO 8601)"
    ),
    limit: int = Query(default=20, ge=1, le=100, description="Events per page"),
    offset: int = Query(default=0, ge=0, description="Events to skip"),
):
    """FR-05: published, upcoming events only, soonest first, one page at a time."""
    return event_service.list_public_events(
        db, q, category, starts_after, starts_before, limit=limit, offset=offset
    )


@router.post("", response_model=EventDetail, status_code=status.HTTP_201_CREATED)
def create_event(body: EventCreate, organizer: Organizer, db: DbSession):
    """FR-07: always created as a draft owned by the caller."""
    event = event_service.create_event(db, body, organizer)
    return event_service.to_detail(db, event, organizer)


@router.get("/{event_id}", response_model=EventDetail)
def get_event(event_id: int, db: DbSession, user: OptionalUser):
    """FR-06: drafts are 404 for everyone except their organizer."""
    event = event_service.get_visible_event(db, event_id, user)
    return event_service.to_detail(db, event, user)


@router.patch("/{event_id}", response_model=EventDetail)
def update_event(event_id: int, body: EventUpdate, organizer: Organizer, db: DbSession):
    """FR-08: owner only; draft or upcoming published; capacity >= active registrations."""
    event = event_service.update_event(db, event_id, body, organizer)
    return event_service.to_detail(db, event, organizer)


@router.post("/{event_id}/publish", response_model=EventDetail)
def publish_event(event_id: int, organizer: Organizer, db: DbSession):
    """FR-12: draft -> published; requires a future start time."""
    event = event_service.publish_event(db, event_id, organizer)
    return event_service.to_detail(db, event, organizer)


@router.post("/{event_id}/cancel", response_model=EventDetail)
def cancel_event(event_id: int, organizer: Organizer, db: DbSession):
    """FR-12: draft -> cancelled, or published -> cancelled before start."""
    event = event_service.cancel_event(db, event_id, organizer)
    return event_service.to_detail(db, event, organizer)


@router.post("/{event_id}/complete", response_model=EventDetail)
def complete_event(event_id: int, organizer: Organizer, db: DbSession):
    """FR-12: published -> completed after the start time has passed."""
    event = event_service.complete_event(db, event_id, organizer)
    return event_service.to_detail(db, event, organizer)


@router.get("/{event_id}/participants", response_model=ParticipantList)
def list_participants(event_id: int, organizer: Organizer, db: DbSession):
    """FR-11: owner only; active registrations with names and dates."""
    return registration_service.list_participants(db, event_id, organizer)


@router.get(
    "/{event_id}/calendar.ics",
    response_class=Response,
    responses={200: {"content": {"text/calendar": {}}, "description": "iCalendar (.ics) file"}},
)
def download_event_calendar(
    event_id: int, request: Request, db: DbSession, user: OptionalUser
) -> Response:
    """Add to calendar: .ics for any event the caller can see."""
    content = calendar_service.event_calendar(db, event_id, user, _site_url(request))
    return Response(
        content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="campusly-event-{event_id}.ics"'},
    )


def _site_url(request: Request) -> str:
    """The public site address. Behind the gateway, ngrok's HTTPS arrives as X-Forwarded-Proto."""
    scheme = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("host") or request.url.netloc
    return f"{scheme}://{host}"
