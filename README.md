# MoinSystems AI Chatbot

Backend API for the MoinSystems public website chatbot, built with FastAPI, PostgreSQL and pgvector (RAG).

## Requirements

- Python 3.11.9 (pinned in `.python-version`)
- A PostgreSQL database with the `pgvector` extension enabled (for example Neon, Supabase or Render Postgres)
- Git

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

## Run the database migrations

```powershell
alembic upgrade head
```

This enables pgvector and creates all six tables. To check the connection on its own:

```powershell
python -m scripts.check_db
```

## Run the app

```powershell
uvicorn app.main:app --reload --port 8000
```

Then open:

- Health check: http://127.0.0.1:8000/api/v1/health
- API docs (not available when `APP_ENV=production`): http://127.0.0.1:8000/docs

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
│   └── main.py         # FastAPI app entry point
├── scripts/            # Helper scripts (for example check_db.py)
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
| `EMBEDDING_MODEL` / `EMBEDDING_DIM` | Embedding model and its vector size |

## Notes

- Leads are used only to send a notification email. There is no CRM integration.
- Changing the embedding model to one with a different vector size requires a new migration.