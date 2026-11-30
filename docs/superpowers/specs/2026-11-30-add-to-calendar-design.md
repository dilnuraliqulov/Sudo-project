# "Add to calendar" + v0.4.0 release — design

Date: 2026-11-30 · Branch: `feature/discover-when-filter` (from `main` at c89a149, v0.3.0) ·
Size: small change

## Intent
Ship a user-facing feature as the next release. A student registered for an event downloads a
`.ics` file and the event lands in Google Calendar, Outlook or their phone calendar.

## Goals
- `GET /api/events/{event_id}/calendar.ics` returns a valid iCalendar (RFC 5545) file.
- "Add to calendar ↓" button on the event page and on My registrations.
- Release as **v0.4.0** (MINOR: new backward-compatible feature).

## Non-goals
- No end-time field and no DB/schema change (user chose a fixed length).
- No calendar subscription feed (all my events), no Google-Calendar-specific link.

## Anti-goals
- Leaking drafts: the file must follow the event page's visibility rules exactly.
- Wrong times: the file must carry absolute UTC times, never naive local times.

## Approaches
- **Backend endpoint builds the file (picked).** Follows route → service pattern, testable with
  pytest, a plain link that works on phones and can be shared.
- Frontend builds a Blob from data it already has. No backend change, but no shareable link and
  no backend tests of the format. Rejected.
- Adding an optional "ends at" field for accurate end times. Rejected by the user for this release
  (DB reset, editor/schemas/tests change, ~3× the work).

## Decided behaviour
- Visibility = `get_visible_event` with `OptionalUser`: drafts and missing events → 404
  ("Event not found" detail as today); no login needed for published/cancelled/completed events.
- Response: `200`, `Content-Type: text/calendar; charset=utf-8`,
  `Content-Disposition: attachment; filename="campusly-event-{id}.ics"`.
- File: `VCALENDAR` (VERSION 2.0, PRODID `-//Campusly//Event Manager//EN`, METHOD PUBLISH) with one
  `VEVENT`:
  - `UID: event-{id}@campusly` (stable, so re-downloading updates the same calendar entry)
  - `DTSTAMP`: now (UTC); `DTSTART`: `starts_at` in UTC (`YYYYMMDDTHHMMSSZ`);
    `DTEND`: `starts_at` + **1 hour** (module constant `CALENDAR_EVENT_DURATION`)
  - `SUMMARY` = title, `LOCATION` = location,
    `DESCRIPTION` = description + blank line + link to the event page `<base>/events/{id}`
  - `STATUS`: `CONFIRMED`, or `CANCELLED` for cancelled events
  - `SEQUENCE`: derived from `updated_at` (epoch seconds) so calendar apps accept updates
- Text escaping per RFC 5545: `\` → `\\`, `;` → `\;`, `,` → `\,`, newline → `\n`; CRLF line
  endings; lines folded at 75 octets (UTF-8 safe, never splitting a character).
- Hand-written, no new dependency.
- Buttons are plain `<a href download>` links, shown only for an **active registration** on a
  **published** event that hasn't started (event page: next to "Cancel registration";
  My registrations: on each such card). Anonymous visitors and organizers' own pages: no button.

## Builder's calls (Claude's proposals)
- Service function in `backend/app/services/calendar.py`; route in `api/routes/events.py`
  returning `Response` (non-JSON, so `response_model` is not applicable — documented with
  `responses={200: {"content": {"text/calendar": {}}}}`).
- Event-page link base URL from the request: scheme from `X-Forwarded-Proto` if present (nginx
  sets it; ngrok terminates HTTPS), host from the `Host` header (nginx passes `$http_host`).
  Vite dev proxy switched to `changeOrigin: false` so the link points at the dev site, not :8000.
- Frontend URL helper `calendarUrl(eventId)` in `frontend/src/data/events.js` with a node test.

## Release steps
1. Changelog: `## [0.4.0] - <date>` with `### Added` above `[0.3.0]`; links
   `[Unreleased]: …/compare/v0.4.0...HEAD`, `[0.4.0]: …/compare/v0.3.0...v0.4.0`.
2. Bump `backend/app/__init__.py`, `frontend/package.json`, `frontend/package-lock.json` to `0.4.0`.
3. `pytest tests` (incl. `test_version.py`) and `npm run check` green.
4. PR → merge → tag `v0.4.0` → GitHub Release from the changelog section (`gh` not installed:
   web UI).
