import hashlib
import re

from app.rag.schemas import KnowledgeRecord


def clean_text(value: str) -> str:
    """Collapse runs of spaces/tabs and 3+ newlines; trim the ends."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def clean_list(values: list[str]) -> list[str]:
    """Trim, lower-case, drop empties and duplicates, keep the original order."""
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        item = value.strip().lower()
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def normalize(record: KnowledgeRecord) -> KnowledgeRecord:
    return record.model_copy(
        update={
            "id": record.id.strip(),
            "title": clean_text(record.title),
            "category": record.category.strip().lower(),
            "tags": clean_list(record.tags),
            "intents": clean_list(record.intents),
            "text": clean_text(record.text),
        }
    )


def content_hash(record: KnowledgeRecord, salt: str = "") -> str:
    """Fingerprint of what gets embedded. The salt holds the embedding settings,
    so changing provider or model also triggers a re-embed."""
    payload = f"{salt}\n{record.text}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest() 
    