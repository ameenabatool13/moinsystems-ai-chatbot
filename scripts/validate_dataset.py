import re
import sys
from collections import Counter
from pathlib import Path

from app.rag.loader import load_jsonl
from app.rag.normalize import normalize

PATH = Path("data/rag_dataset_v2.jsonl")


def main() -> None:
    records, errors = load_jsonl(PATH)
    records = [normalize(r) for r in records]

    print(f"Valid records: {len(records)}")
    print(f"Errors: {len(errors)}")
    for error in errors:
        print("  -", error)

    print("By status:", dict(Counter(r.metadata.get("data_status") for r in records)))
    print("By category:", dict(Counter(r.category for r in records)))

    lengths = [len(r.text) for r in records]
    if lengths:
        print(f"Text length (chars): min {min(lengths)}, max {max(lengths)}")

    crm = [r.id for r in records if re.search(r"\bcrm\b", r.text, re.IGNORECASE)]
    print("Records mentioning CRM:", crm or "none")

    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()