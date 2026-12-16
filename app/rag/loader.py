import json
from pathlib import Path

from pydantic import ValidationError

from app.rag.schemas import KnowledgeRecord


def load_jsonl(path: Path) -> tuple[list[KnowledgeRecord], list[str]]:
    """Read a JSONL file. Returns (valid records, error messages)."""
    records: list[KnowledgeRecord] = []
    errors: list[str] = []
    seen_ids: set[str] = set()

    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue

            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"line {line_no}: invalid JSON ({exc.msg})")
                continue

            try:
                record = KnowledgeRecord.model_validate(raw)
            except ValidationError as exc:
                record_id = raw.get("id", "?") if isinstance(raw, dict) else "?"
                for err in exc.errors():
                    field = ".".join(str(part) for part in err["loc"])
                    errors.append(f"line {line_no} ({record_id}): {field} {err['msg']}")
                continue

            if record.id in seen_ids:
                errors.append(f"line {line_no}: duplicate id '{record.id}'")
                continue

            seen_ids.add(record.id)
            records.append(record)

    return records, errors