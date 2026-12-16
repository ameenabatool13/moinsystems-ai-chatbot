import json
from pathlib import Path

from openpyxl import load_workbook

SOURCE = Path("data/MoinSystems_RAG_Dataset_v2.xlsx")
OUTPUT = Path("data/rag_dataset_v2.jsonl")
DATASET_VERSION = "v2"


def split_list(value) -> list[str]:
    """'a, b, c' -> ['a', 'b', 'c']; empty cell -> []"""
    if not value:
        return []
    return [item.strip() for item in str(value).split(",") if item.strip()]


def main() -> None:
    wb = load_workbook(SOURCE, read_only=True)
    rows = wb["RAG_Knowledge"].iter_rows(values_only=True)

    header = [str(h).strip() for h in next(rows) if h]
    records = []
    for row in rows:
        data = dict(zip(header, row))
        if not data.get("ID"):  # the sheet has many empty rows
            continue
        records.append(
            {
                "id": str(data["ID"]).strip(),
                "title": str(data["Title"]).strip(),
                "category": str(data["Category"]).strip(),
                "tags": split_list(data["Tags"]),
                "intents": split_list(data["Intents"]),
                "text": str(data["Content"]).strip(),
                "metadata": {
                    "data_status": data.get("Data Status"),
                    "source_basis": data.get("Source Basis"),
                    "dataset_version": DATASET_VERSION,
                },
            }
        )

    with OUTPUT.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"Wrote {len(records)} records to {OUTPUT}")


if __name__ == "__main__":
    main()