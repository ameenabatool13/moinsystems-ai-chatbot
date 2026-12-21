# Day 7: React + TypeScript widget

**Day/Milestone:** Day 7, widget and API contract readiness

**Completed**
- 7.1 shell: launcher, panel, header, message list, composer, loading, error, close
- 7.2 typed API client: sessions, chat messages, lead-capture (feedback skipped, see Decision)
- 7.3 session handling in sessionStorage; 7.4 chat rendering with timestamps
- 7.5/7.6 lead form for missing fields with inline friendly errors (client + server 422)
- 7.7 timeout, retry, 429 countdown, duplicate-click guard
- 7.8 accessibility: dialog/log/status roles, labels, focus management, Escape, focus rings
- 7.9 responsive: desktop, tablet, full-screen mobile, safe-area insets
- 7.10 no backend logic in the widget; `npm run check-secrets` scans the bundle

**Files Changed:** `widget/**` (new), `docs/day7.md`

**Tests:** 22 widget tests pass (`npm test`), `npm run build` passes (JS 231 kB, 72 kB gzip),
bundle smoke-tested in jsdom (launcher renders, panel opens, destroy works).

**Issues**
- `Retry-After` is exposed to the browser through `expose_headers=["Retry-After", "X-Request-ID"]` on CORSMiddleware in `app/main.py`, so the 429 countdown uses the real value.
- Manual checklist items 35 to 41 were run in a real browser against the local backend and passed.

**Decision**
- No feedback UI: the backend has no endpoint and the milestone calls it optional.
- Close = minimize; the conversation is kept for the tab session.
- The lead form renders inside the message scroller (one scroll area), after the last message.

**Next Step:** manual checklist 35 to 41, then Day 8 integration.
