# Security Checklist

- Secrets and API keys are read only from environment variables.
- `.env` is ignored by Git and `.env.example` contains placeholders only.
- CORS has an explicit origin allowlist; production never uses wildcard origins.
- Chat, session, and lead endpoints have configurable in-process rate limits.
- Request bodies are capped by `MAX_REQUEST_BODY_BYTES`; chat text is capped.
- Visitor and retrieved text are untrusted and prompt instructions are not followed.
- Emails and phone numbers are redacted from structured logs.
- Lead and subject text are HTML-escaped and CR/LF header characters are removed.
- Lead notifications are protected by the separate `INTERNAL_TOKEN`; admin endpoints require `ADMIN_TOKEN`.
- A lead already marked sent is never re-sent; repeated notification requests return the original result.
- Visitors are told details were sent only after provider status is confirmed as sent.
