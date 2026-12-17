import re
from dataclasses import dataclass

from app.rag.retriever import RetrievedChunk

MAX_CONTEXT_CHARS = 6000
DUPLICATE_OVERLAP = 0.90

# Metadata keys that are safe to show the model. Empty until we check what your records contain.
SAFE_METADATA_KEYS: tuple[str, ...] = ()


@dataclass
class BuiltContext:
    text: str
    chunks: list[RetrievedChunk]  # the chunks that actually made it in


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))


def _overlap(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _format_block(index: int, chunk: RetrievedChunk) -> str:
    header = f"[Source {index}] {chunk.title}"
    if chunk.category:
        header += f" (category: {chunk.category})"
    lines = [header, chunk.content.strip()]
    for key in SAFE_METADATA_KEYS:
        value = chunk.metadata.get(key)
        if value:
            lines.append(f"{key}: {value}")
    return "\n".join(lines)


def build_context(
    chunks: list[RetrievedChunk],
    *,
    max_chars: int = MAX_CONTEXT_CHARS,
) -> BuiltContext:
    kept: list[RetrievedChunk] = []
    kept_tokens: list[set[str]] = []
    blocks: list[str] = []
    total = 0

    for chunk in chunks:  # already ordered best score first
        if any(chunk.record_id == k.record_id for k in kept):
            continue
        tokens = _tokens(chunk.content)
        if any(_overlap(tokens, t) >= DUPLICATE_OVERLAP for t in kept_tokens):
            continue
        block = _format_block(len(kept) + 1, chunk)
        if total + len(block) > max_chars:
            break
        kept.append(chunk)
        kept_tokens.append(tokens)
        blocks.append(block)
        total += len(block) + 2

    return BuiltContext(text="\n\n".join(blocks), chunks=kept)