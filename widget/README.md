# MoinSystems chat widget

React + TypeScript widget that talks to the FastAPI backend. It contains no AI, RAG,
provider, database or email logic and no secrets. The only setting is the public API URL.

## Commands (run inside `widget/`)
    npm install
    npm run dev           # demo page at http://localhost:5173 (backend on :8000)
    npm test              # 22 tests: API client + critical UI flows
    npm run build         # typecheck + static bundle in dist/
    npm run check-secrets # fails if dist/ contains keys, DB URLs or SMTP code

## Embed the built bundle
    <script src="moin-chat-widget.js" data-api-base-url="https://YOUR-API"></script>
    <link rel="stylesheet" href="moin-chat-widget.css">
or, with options:
    MoinChat.init({ apiBaseUrl: "https://YOUR-API", title: "...", supportEmail: "...", showTimestamps: true })

The page origin must be listed in the backend `ALLOWED_ORIGINS`.

## Theming
Override CSS variables on `.mc-root` (`--mc-ink`, `--mc-accent`, ...).

## Behaviour notes
- Session token and messages live in `sessionStorage` (survive refresh, end with the tab).
- Expired session (401): a new one is created and the message is re-sent once.
- 429: send is disabled with a countdown (`Retry-After`, default 30s).
- Backend error text is never shown; the widget uses its own wording.
