
import sys
from pathlib import Path

from app.rag.embeddings import EmbeddingError
from app.rag.ingest import IngestionError, ingest

PATH = Path("data/rag_dataset_v2.jsonl")


def main() -> None:
    try:
        stats = ingest(PATH)
    except (IngestionError, EmbeddingError) as exc:
        print("Ingestion failed:", exc)
        sys.exit(1)

    print(f"Dataset version: {stats['version']}")
    print(f"Records in file: {stats['total']}")
    print(f"Created: {stats['created']} | Updated: {stats['updated']} | "
          f"Unchanged: {stats['unchanged']} | Removed: {stats['removed']}")


if __name__ == "__main__":
    main()