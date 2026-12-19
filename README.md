# MoinSystems AI Chatbot

Backend API for the MoinSystems public website chatbot, built with FastAPI, PostgreSQL and pgvector (RAG).

## Requirements

- Python 3.11.9 (pinned in `.python-version`)
- A PostgreSQL database with the `pgvector` extension enabled (for example Neon, Supabase or Render Postgres)
- Git
- An OpenAI API key for real embeddings (not needed for pipeline testing, see below)

## Setup

1. Create and activate a virtual environment (Windows PowerShell):

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install the dependencies:

   ```powershell
   pip install -r requirements-dev.txt
   ```

3. Create your local settings file and fill in the values:

   ```powershell
   Copy-Item .env.example .env
   ```

   Open `.env` and set at least `DATABASE_URL` to your PostgreSQL connection string.
   Never commit `.env`. It is listed in `.gitignore`.

Do not rename or move the project folder after creating `.venv`, because the
virtual environment stores absolute paths. If you must, delete `.venv` and recreate it.

## Run the database migrations

```powershell
alembic upgrade head
```

This enables pgvector, creates all six tables and adds the vector index. To check the connection on its own:

```powershell
python -m scripts.check_db
```

## Load the knowledge base (RAG ingestion)

The dataset is not stored in the repository. Put the approved dataset
workbook at `data/MoinSystems_RAG_Dataset_v2.xlsx`, then run these in order:

```powershell
python -m scripts.xlsx_to_jsonl      # xlsx -> data/rag_dataset_v2.jsonl
python -m scripts.validate_dataset   # schema, duplicate IDs, text checks
alembic upgrade head                 # tables + vector index
python -m scripts.ingest_rag         # embed and upsert (safe to re-run)
python -m scripts.verify_ingestion   # checks + docs/ingestion_validation_report.md
```

What each step does:

- `xlsx_to_jsonl` reads the `RAG_Knowledge` sheet and writes one JSON record per line.
- `validate_dataset` checks required fields, duplicate IDs and empty text, and lists records that mention a CRM.
- `ingest_rag` normalizes the text, creates embeddings and upserts one chunk per record by its stable ID. Running it again updates changed records and skips unchanged ones, so no duplicates are created.
- `verify_ingestion` checks counts, embeddings, vector dimensions, metadata, the index and a similarity query, then writes the report.

Embeddings are controlled by `EMBEDDING_PROVIDER` in `.env`:

- `openai` uses the OpenAI embedding model and needs `OPENAI_API_KEY`.
- `fake` creates repeatable dummy vectors. Use it only to test the pipeline. The vectors have no meaning for search, so re-run ingestion with `openai` before using retrieval.

Changing the provider or model changes every record's fingerprint, so the next `ingest_rag` run re-embeds all records automatically.

## Run the app

```powershell
uvicorn app.main:app --reload --port 8000
```

Then open:

- Health check: http://127.0.0.1:8000/api/v1/health
- API docs (not available when `APP_ENV=production`): http://127.0.0.1:8000/docs

The chat endpoint is `POST /api/v1/chat/messages`. Send a Pydantic-validated JSON
body containing `session_token` and `message`:

```json
{"session_token":"replace-with-your-session-token","message":"What services do you offer?"}
```

Set `LLM_PROVIDER=fake` for offline tests. `openai` and `anthropic` require the
corresponding API key and are switchable without code changes.

Day 5 session and lead endpoints:

- `POST /api/v1/sessions` creates a server-generated session token.
- `POST /api/v1/chat/messages` requires an active, non-expired session token.
- `POST /api/v1/lead-capture` updates session-scoped lead fields and returns missing required fields.

`SESSION_TTL_HOURS` controls session expiry. Lead details are stored only for
follow-up email delivery and are never submitted to a CRM.

Day 6 email and security settings are documented in `.env.example`.
Use `EMAIL_PROVIDER=fake` for offline tests. SMTP credentials are only needed
for live email delivery. The lead-notification endpoint requires the separate `INTERNAL_TOKEN`, and
admin endpoints require `ADMIN_TOKEN`. Staging and production also require an
`APP_SECRET` of at least 32 characters. Live reindexing is not implemented and
returns `501 Not Implemented`.

Keep `TRUSTED_PROXY=false` unless the application is behind Render's proxy.
When enabled, the rate limiter trusts the final address in `X-Forwarded-For`,
which must be appended by that proxy.

The health endpoint returns `200` when the database is reachable and `503` when it is not. It never exposes connection details.

## Run the tests

```powershell
pytest -v
```

## Folder structure

```
moin-ai-chatbot/
├── app/
│   ├── api/v1/         # API routes (health endpoint)
│   ├── core/           # Settings loaded from environment variables
│   ├── db/             # Database engine, models and Alembic migrations
│   ├── rag/            # Dataset loading, validation, normalizing, embeddings, ingestion
│   └── main.py         # FastAPI app entry point
├── data/               # Local dataset files (not committed)
├── docs/               # Generated reports (ingestion validation report)
├── scripts/            # Command-line helpers (conversion, validation, ingestion, checks)
├── tests/              # Automated tests
├── .env.example        # Template for local settings (no real secrets)
├── alembic.ini         # Alembic configuration
├── requirements.txt    # Runtime dependencies
└── requirements-dev.txt  # Runtime + development dependencies
```

## Configuration

All settings come from environment variables (see `.env.example`). The main ones:

| Variable | Purpose |
|---|---|
| `APP_ENV` | `local`, `staging` or `production` |
| `DATABASE_URL` | PostgreSQL connection string |
| `ALLOWED_ORIGINS` | Comma-separated list of allowed frontend origins |
| `LLM_PROVIDER` | `openai` or `anthropic` |
| `OPENAI_MODEL` / `ANTHROPIC_MODEL` | Model selected for the corresponding LLM provider |
| `EMBEDDING_PROVIDER` | `openai` (real) or `fake` (pipeline testing only) |
| `EMBEDDING_MODEL` / `EMBEDDING_DIM` | Embedding model and its vector size |
| `APP_SECRET` | At least 32 characters in staging and production |
| `INTERNAL_TOKEN` / `ADMIN_TOKEN` | Separate tokens for internal notification and admin endpoints |
| `TRUSTED_PROXY` | Set true only when a trusted proxy supplies `X-Forwarded-For` |

## Notes

- Leads are used only to send a notification email. There is no CRM integration.
- Changing the embedding model to one with a different vector size requires a new migration.
- Two dataset records are flagged `requires_verified_source_material` (portfolio and tech stack). They are loaded but marked in their metadata until the company supplies verified content.