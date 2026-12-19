# Day 6: Milestone

## Completed
- Added SMTP and fake email providers with safe provider errors.
- Added plain-text and HTML lead notification templates.
- Added transient retry handling and duplicate-send protection.
- Added email notification persistence on every send attempt.
- Added CORS, body limits, in-process rate limits, protected internal/admin routes, and JSON request logging.
- Added CR/LF and HTML neutralization for notification content.
- Added `docs/security_checklist.md`.

## Files Changed
- Added `app/email/`, `app/core/logging.py`, `app/core/security.py`, `app/api/v1/admin.py`, security tests, and Day 6 docs.
- Updated settings, `.env.example`, `app/main.py`, lead API, and README.

## Tests
- Run `python -m pytest -q`.

## Issues
- Live SMTP delivery requires SMTP host, credentials, and TLS configuration.
- Live reindex is intentionally a protected placeholder until ingestion is exposed safely.

## Decision
- False success is prevented: the visitor-facing notification result is sent only after provider status `sent`.
- Duplicate lead notifications are prevented by checking existing `EmailNotification.status == "sent"` rows.

## Next Step
- Final review and deployment readiness.
