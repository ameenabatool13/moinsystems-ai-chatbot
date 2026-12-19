import logging
import sys

from app.rag.retriever import retrieve

logging.basicConfig(level=logging.WARNING)


def main() -> None:
    if len(sys.argv) < 2:
        print('Usage: python -m scripts.try_retrieval "your question"')
        sys.exit(1)

    result = retrieve(" ".join(sys.argv[1:]))
    print("Query:", result.query)
    print("No context:", result.no_context)
    for chunk in result.candidates:
        kept = "KEEP" if chunk in result.chunks else "drop"
        print(f"  [{kept}] {chunk.score:.3f}  {chunk.record_id}  ({chunk.title})")


if __name__ == "__main__":
    main()