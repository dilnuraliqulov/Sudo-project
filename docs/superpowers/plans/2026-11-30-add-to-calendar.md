# "Add to calendar" + v0.4.0 Release Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let registered students download an event as a `.ics` calendar file, and release it as v0.4.0.

**Architecture:** A pure iCalendar builder in a new service module plus a thin public route `GET /api/events/{event_id}/calendar.ics` that reuses `get_visible_event` for draft visibility. The frontend shows a plain download link where a student has an active registration on an upcoming published event.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 (sync), pytest + TestClient; React + React Router, `node --test`, ESLint, Vite.

**Spec:** `docs/superpowers/specs/2026-11-30-add-to-calendar-design.md`

## Global Constraints

- No DB/schema change, no new dependency (backend or frontend).
- Event length in the file: fixed `CALENDAR_EVENT_DURATION = timedelta(hours=1)`.
- All times in the file are UTC, format `YYYYMMDDTHHMMSSZ`.
- `UID:event-{id}@campusly`; `PRODID:-//Campusly//Event Manager//EN`; CRLF line endings; lines folded at ≤75 octets without splitting a UTF-8 character.
- Drafts and missing events → 404 with detail `"Event not found"`, except the draft's owner (with token).
- Response headers: `Content-Type: text/calendar; charset=utf-8`, `Content-Disposition: attachment; filename="campusly-event-{id}.ics"`.
- Project rules from `CLAUDE.md`: sync `def` endpoints, `Annotated` deps from `api/deps.py`, absolute `app.` imports, type hints, 100-char lines, service does the work, route stays thin.
- Version `0.4.0` must match in `backend/app/__init__.py`, `frontend/package.json` (+ root entries in `package-lock.json`) and the newest `## [x.y.z]` in `CHANGELOG.md`.
- Leave `stash@{0}` (README CI section) untouched.

## Review Focus

1. Non-ASCII text (Uzbek/Cyrillic titles, emoji) in long descriptions → folding never splits a character; unfolding restores the text. Test in Task 1.
2. Start time near Tashkent midnight → `DTSTART` is the correct UTC instant (e.g. 2099-01-01 02:00+05:00 → `20981231T210000Z`). Test in Task 1.
3. Organizer edits the event after a student downloaded it → same `UID`, higher `SEQUENCE`, so calendar apps update instead of duplicating. Test in Task 1.
4. Descriptions with Windows line endings (`\r\n`) or lone `\r` → become `\n` escapes, never raw CR inside a line. Test in Task 1.
5. Student's event gets cancelled → button disappears (event not `published`) and a fresh download says `STATUS:CANCELLED`. Backend tested in Task 1; button checked manually in Task 2.

---

### Task 1: iCalendar builder and download endpoint

**Files:**
- Create: `backend/app/services/calendar.py`
- Modify: `backend/app/api/routes/events.py` (new route after `list_participants`)
- Test: `tests/test_calendar.py`

**Interfaces:**
- Produces:
  - `CALENDAR_EVENT_DURATION: timedelta` (1 hour)
  - `build_event_calendar(event: Event, event_url: str, now: datetime) -> str` — pure; full file text with CRLF.
  - `event_calendar(db: Session, event_id: int, user: User | None, site_url: str) -> str` — visibility check via `event_service.get_visible_event`, then builds with `event_url = f"{site_url}/events/{event.id}"` and `now = utcnow()`.
  - Route `download_event_calendar(event_id: int, request: Request, db: DbSession, user: OptionalUser) -> Response` at `GET /api/events/{event_id}/calendar.ics`.
  - Site URL rule (private helper in the route module): scheme = `X-Forwarded-Proto` header if present else `request.url.scheme`; host = `Host` header (fallback `request.url.netloc`); no trailing slash.

- [ ] **Step 0: Backend environment** (no venv exists yet). From `backend/`: `python -m venv .venv`, activate, `pip install -r requirements.txt pytest httpx`. From repo root: `pytest tests -q` → all existing tests pass (baseline).

- [ ] **Step 1: Write the failing tests** in `tests/test_calendar.py`

Helpers in the test file: `unfold(text) = text.replace("\r\n ", "")`; `prop(text, name)` returns the value of the first unfolded line starting with `name + ":"`.

Endpoint tests (fixtures `client`, `make_organizer`, `make_user`, `create_event`, `insert_event`, `auth_header` from `tests/conftest.py`):

```python
def test_published_event_downloads_as_calendar_file(client, make_organizer, create_event):
    org = make_organizer("org@uni.uz"); ev = create_event(org)
    r = client.get(f"/api/events/{ev['id']}/calendar.ics")          # anonymous
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/calendar; charset=utf-8"
    assert r.headers["content-disposition"] == f'attachment; filename="campusly-event-{ev["id"]}.ics"'
    body = r.text
    assert body.startswith("BEGIN:VCALENDAR\r\n") and body.endswith("END:VCALENDAR\r\n")
    assert "\n" not in body.replace("\r\n", "")
    text = unfold(body)
    assert prop(text, "UID") == f"event-{ev['id']}@campusly"
    assert prop(text, "SUMMARY") == "Python Workshop"
    assert prop(text, "LOCATION") == "UCA220"
    assert prop(text, "STATUS") == "CONFIRMED"
    start = datetime.strptime(prop(text, "DTSTART"), "%Y%m%dT%H%M%SZ")
    end = datetime.strptime(prop(text, "DTEND"), "%Y%m%dT%H%M%SZ")
    assert end - start == timedelta(hours=1)
    assert start.replace(tzinfo=UTC) == datetime.fromisoformat(ev["starts_at"]).replace(microsecond=0)

def test_draft_calendar_is_hidden_except_from_its_organizer(...):
    # draft: anonymous → 404 {"detail": "Event not found"}; other user → 404; owner (headers) → 200

def test_missing_event_calendar_is_404(client):  # /api/events/999999/calendar.ics → 404

def test_cancelled_event_calendar_is_marked_cancelled(...):
    # create published, POST /cancel as owner, download → STATUS == "CANCELLED"

def test_calendar_links_back_to_the_event_page(client, make_organizer, create_event):
    r = client.get(url, headers={"Host": "campus.example", "X-Forwarded-Proto": "https"})
    assert f"https://campus.example/events/{id}" in unfold(r.text)
```

Builder unit tests (use `types.SimpleNamespace(id, title, description, location, starts_at, status, updated_at)` as the event; `now = datetime(2099, 1, 1, tzinfo=UTC)`):

```python
def test_text_is_escaped():
    # title "Talk, Q&A; part 1", description "Line 1\r\nLine 2\rLine 3 \\ end"
    assert prop(text, "SUMMARY") == r"Talk\, Q&A\; part 1"
    assert prop(text, "DESCRIPTION").startswith(r"Line 1\nLine 2\nLine 3 \\ end\n\n")
    assert "\r" not in text.replace("\r\n", "")

def test_long_non_ascii_lines_fold_without_splitting_characters():
    # description = "Oʻzbekiston talabalari uchun tadbir — Ўзбек 🎉 " * 10
    for line in body.split("\r\n"): assert len(line.encode()) <= 75   # each line decodes as UTF-8 (str)
    assert "Oʻzbekiston talabalari uchun tadbir — Ўзбек 🎉" in unfold(body)

def test_start_is_converted_to_utc():
    # starts_at = datetime(2099,1,1,2,0, tzinfo=timezone(timedelta(hours=5)))
    assert prop(text, "DTSTART") == "20981231T210000Z" and prop(text, "DTEND") == "20981231T220000Z"

def test_edits_keep_uid_and_raise_sequence():
    # same event with updated_at +1 minute → same UID, int(SEQUENCE) strictly larger
```

- [ ] **Step 2: Run tests to verify they fail**

Run (repo root): `pytest tests/test_calendar.py -v`
Expected: FAIL / collection error — `app.services.calendar` does not exist, endpoint returns 404.

- [ ] **Step 3: Implement `backend/app/services/calendar.py`**

Lines in order: `BEGIN:VCALENDAR`, `VERSION:2.0`, `PRODID:…`, `CALSCALE:GREGORIAN`, `METHOD:PUBLISH`, `BEGIN:VEVENT`, `UID`, `DTSTAMP` (now), `DTSTART`, `DTEND`, `SEQUENCE` (`int(updated_at.timestamp())`), `SUMMARY`, `LOCATION`, `DESCRIPTION` (`description + "\n\n" + event_url`), `URL:{event_url}`, `STATUS`, `END:VEVENT`, `END:VCALENDAR`; join with `\r\n`, trailing `\r\n`.
Escaping order matters: normalise `\r\n`/`\r` → `\n`, then `\` → `\\`, then `;` `,`, then `\n` → `\n` literal.
Folding: accumulate characters while the UTF-8 byte length stays ≤ 75 (first line) / ≤ 74 after the leading space on continuation lines; break before a character that would exceed.
Datetimes: `.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")`.

- [ ] **Step 4: Add the route** in `backend/app/api/routes/events.py`

`@router.get("/{event_id}/calendar.ics", response_class=Response, responses={200: {"content": {"text/calendar": {}}, "description": "iCalendar (.ics) file"}})`; body calls `calendar_service.event_calendar(...)` and returns `Response(content, media_type="text/calendar; charset=utf-8", headers={"Content-Disposition": ...})`. Docstring: `"""Add to calendar: .ics for any event the caller can see."""`

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_calendar.py -v` → all PASS. Then `pytest tests -q` → whole suite PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/services/calendar.py backend/app/api/routes/events.py tests/test_calendar.py
git commit -m "feat: add .ics calendar download for events"
```

### Task 2: "Add to calendar" buttons

**Files:**
- Modify: `frontend/src/data/events.js` (add `calendarUrl`)
- Modify: `frontend/src/pages/EventPage.jsx:48` (booking panel)
- Modify: `frontend/src/pages/RegistrationsPage.jsx:25` (card actions)
- Modify: `frontend/vite.config.js` (`changeOrigin: false`)
- Modify: `CHANGELOG.md` (`## [Unreleased]`)
- Test: `frontend/tests/events.test.mjs`
- Add to commit: the spec and this plan under `docs/superpowers/`

**Interfaces:**
- Consumes: `GET /api/events/{event_id}/calendar.ics` from Task 1.
- Produces: `export function calendarUrl(eventId: number | string): string` → `` `/api/events/${eventId}/calendar.ics` ``.

- [ ] **Step 1: Failing test** (append to `frontend/tests/events.test.mjs`, add `calendarUrl` to the import):

```js
test('calendar download link points at the event .ics endpoint', () => {
  assert.equal(calendarUrl(42), '/api/events/42/calendar.ics')
  assert.equal(calendarUrl('7'), '/api/events/7/calendar.ics')
})
```

- [ ] **Step 2: Run** (in `frontend/`) `npm test` → FAIL: `calendarUrl` is not exported.

- [ ] **Step 3: Implement `calendarUrl`**; run `npm test` → PASS.

- [ ] **Step 4: Buttons**
  - EventPage: in the `registered && upcoming` branch, when not confirming and `event.status === 'published'`, render `<a className="button full-width" href={calendarUrl(event.id)} download>Add to calendar ↓</a>` above the "Cancel registration" button.
  - RegistrationsPage: on each card where `event.status === 'published' && Date.parse(event.starts_at) > now`, render `<a className="text-link" href={calendarUrl(event.id)} download>Add to calendar ↓</a>` after "View event ↗".
  - `vite.config.js`: `changeOrigin: false` so the backend sees the dev site's host for the link inside the file.

- [ ] **Step 5: Changelog** — under `## [Unreleased]`:

```markdown
### Added

- "Add to calendar" for registered students: a download on the event page and in My
  registrations adds the event to Google Calendar, Outlook or a phone calendar. Each event has
  a public `GET /api/events/{event_id}/calendar.ics` file (drafts stay hidden); calendar entries
  last one hour, and a cancelled event's file is marked cancelled.
```

- [ ] **Step 6: Verify**
Run (in `frontend/`): `npm run check` → tests pass, lint clean, build succeeds.
Manual (backend + `npm run dev`): log in as a student, register for an event → "Add to calendar ↓" appears on the event page and My registrations; the downloaded file imports into a calendar app at the right Tashkent time; not shown when logged out, for unregistered events, or after the organizer cancels the event.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/data/events.js frontend/src/pages/EventPage.jsx frontend/src/pages/RegistrationsPage.jsx frontend/vite.config.js frontend/tests/events.test.mjs CHANGELOG.md docs/superpowers
git commit -m "feat: add Add to calendar buttons for registered events"
```

### Task 3: Release v0.4.0

**Files:** `CHANGELOG.md`, `backend/app/__init__.py`, `frontend/package.json`, `frontend/package-lock.json`

- [ ] **Step 1:** Move the `[Unreleased]` content into `## [0.4.0] - <release date>` above `## [0.3.0]`, keep an empty `## [Unreleased]`, and update links:

```markdown
[Unreleased]: https://github.com/dilnuraliqulov/Sudo-project/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/dilnuraliqulov/Sudo-project/compare/v0.3.0...v0.4.0
```

- [ ] **Step 2:** `__version__ = "0.4.0"`; in `frontend/`: `npm version 0.4.0 --no-git-tag-version`.

- [ ] **Step 3: Verify** — `pytest tests -v` (repo root) → all pass incl. `tests/test_version.py`; `npm run check` (in `frontend/`) → pass.

- [ ] **Step 4: Commit** (push is the user's call — ask first)

```bash
git add CHANGELOG.md backend/app/__init__.py frontend/package.json frontend/package-lock.json
git commit -m "chore: release v0.4.0"
```

- [ ] **Step 5: Publish (user, after approval):** push the branch, open PR "Add to calendar (v0.4.0)", merge after CI, then `git checkout main && git pull && git tag -a v0.4.0 -m "v0.4.0" && git push origin v0.4.0`, and create the GitHub Release from tag `v0.4.0` with the `## [0.4.0]` changelog section. Expected after deploy: `/api/health` → `{"status": "ok", "version": "0.4.0"}`, footer shows `Campusly v0.4.0`.
