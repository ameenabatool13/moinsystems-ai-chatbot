import re

from app.rag.normalize import clean_text

MAX_HISTORY_TURNS = 2
MAX_PREVIOUS_CHARS = 200
VERY_SHORT_WORDS = 3
FOLLOW_UP_MAX_WORDS = 14

REFERENCE_WORDS = {
    "it", "its", "that", "this", "those", "these", "them", "they",
    "there", "one", "ones", "also", "too",
}
REFERENCE_PHRASES = ("what about", "how about", "the same", "and for")


def needs_history(message: str) -> bool:
    """True when the message probably leans on an earlier turn."""
    lowered = message.lower()
    words = re.findall(r"[a-z']+", lowered)
    if not words:
        return False
    if len(words) <= VERY_SHORT_WORDS:
        return True
    if len(words) > FOLLOW_UP_MAX_WORDS:
        return False
    return bool(REFERENCE_WORDS & set(words)) or any(p in lowered for p in REFERENCE_PHRASES)


def build_search_query(message: str, history: list[dict] | None = None) -> str:
    """Return the text to embed. History items look like {"role": "user", "content": "..."}."""
    current = clean_text(message)
    if not history or not needs_history(current):
        return current

    previous = [
        clean_text(turn["content"])[:MAX_PREVIOUS_CHARS]
        for turn in history
        if turn.get("role") == "user" and turn.get("content")
    ]
    # The chat route may already have appended the current message to the history
    if previous and previous[-1] == current[:MAX_PREVIOUS_CHARS]:
        previous = previous[:-1]
    previous = previous[-MAX_HISTORY_TURNS:]
    if not previous:
        return current

    # Current message first, so the 500-character cap never cuts it off
    return f"{current} (earlier question: {' | '.join(previous)})"