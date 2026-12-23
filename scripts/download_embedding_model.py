"""Download and warm up the local embedding model.

Run once on your PC, and in the server build step, so the first visitor never waits for a download:
  python -m scripts.download_embedding_model
"""

import sys

from app.core.config import get_settings
from app.rag.embeddings import EmbeddingError, embed_texts


def main() -> None:
    settings = get_settings()
    if settings.embedding_provider != "local":
        print(f"EMBEDDING_PROVIDER is '{settings.embedding_provider}', nothing to download.")
        return
    print(f"Loading {settings.embedding_model} (cache: {settings.embedding_cache_dir or 'default'}) ...")
    try:
        vector = embed_texts(["warm-up sentence"])[0]
    except EmbeddingError as exc:
        print("Failed:", exc)
        sys.exit(1)
    print(f"OK. Vector size: {len(vector)} (expected {settings.embedding_dim}).")


if __name__ == "__main__":
    main()
