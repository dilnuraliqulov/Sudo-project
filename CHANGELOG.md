# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.4.0] - 2026-11-30

### Added

- "Add to calendar" for registered students: a download on the event page and in My
  registrations adds the event to Google Calendar, Outlook or a phone calendar. Each event has
  a public `GET /api/events/{event_id}/calendar.ics` file (drafts stay hidden); calendar entries
  last one hour, and a cancelled event's file is marked cancelled.

## [0.3.0] - 2026-11-30

### Added

- `GET /api/events` accepts optional `starts_after` and `starts_before` query parameters
  (ISO 8601 with a time zone offset, e.g. `2026-12-01T00:00:00+05:00`) to list only events
  starting in that range. The range includes `starts_after` and excludes `starts_before`, and
  combines with `q` and `category`. A reversed range returns 400; a time without an offset
  returns 422. Requests without these parameters behave exactly as before.

## [0.2.0] - 2026-11-30

### Added

- `GET /api/health` now returns the running backend version: `{"status": "ok", "version": "0.2.0"}`.
  The same version is shown in the interactive API docs (`/docs`).
- The website footer shows the running backend version (for example `Campusly v0.2.0`).
  Nothing extra is shown if the health request fails.
- This `CHANGELOG.md` and a "Versioning and changelog" section in the README.
- A test (`tests/test_version.py`) that keeps the backend version, `frontend/package.json`
  and the newest changelog entry in sync.
- A changelog item in the pull request template checklist.

### Changed

- The Docker health check and `devops/verify_routing.py` now check `status == "ok"` instead of
  the exact health body, so the new `version` field does not break them.
- The tests Docker image now includes `CHANGELOG.md` and `frontend/package.json`.

## [0.1.0] - 2026-11-23

Baseline release summarising the project as it stood before versioning was introduced.

### Added

- FastAPI backend: sign-up, login and logout with JWT authentication, user profile endpoints,
  and the `user` / `organizer` roles.
- Event management for organizers: create, edit, publish, cancel and complete events, and view
  participants; drafts are visible only to their organizer.
- Event registration for users with capacity checks, cancellation and re-registration.
- Organizer seed script and optional demo seed data.
- pytest suite for authentication, events, registrations and permissions.
- React/Vite frontend (Campusly): home page with event search and filtering, login, signup,
  profile, my registrations and the organizer workspace.
- Docker setup: backend and test images, an Nginx gateway serving the website and API on one
  address, an optional ngrok tunnel, and test-gated deployment.
- CI/CD pipeline (GitHub Actions) running backend tests and frontend checks.
- GitHub pull request template, bug report and feature request issue templates, and a
  `CODEOWNERS` file.

[Unreleased]: https://github.com/dilnuraliqulov/Sudo-project/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/dilnuraliqulov/Sudo-project/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/dilnuraliqulov/Sudo-project/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/dilnuraliqulov/Sudo-project/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/dilnuraliqulov/Sudo-project/releases/tag/v0.1.0
