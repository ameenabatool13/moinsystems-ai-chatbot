# Day 4: Milestone

## Completed
- Added switchable OpenAI, Anthropic, and fake LLM providers.
- Added ordered prompt assembly and deterministic intent routing.
- Added the non-streaming chat endpoint and safe unknown-answer fallback.
- Added chat schemas, lead-state data shape, provider errors, and focused offline tests.

## Files Changed
- Added `app/llm/`, `app/chat/`, `app/schemas/`, `app/rag/prompts.py`, and `app/api/v1/chat.py`.
- Updated settings, `.env.example`, `app/main.py`, and README configuration.

## Tests
- Run `python -m pytest -q`.

## Issues
- Live OpenAI or Anthropic calls require provider API credentials.
- Session persistence and lead capture remain for Day 5.

## Decision
- Streaming is deferred for v1. A single atomic JSON response is simpler and ensures the intent and lead state are returned consistently.

## Next Step
- Implement Day 5 session persistence, lead state extraction, and server-side validation.
