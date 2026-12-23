"""Local, in-process embeddings (fastembed, ONNX, CPU). No API key and no per-call cost.

The model files are downloaded once on first use (about 70 MB for the default model) and cached.
Set EMBEDDING_CACHE_DIR to keep the cache inside the project folder (used on the server).
"""

from functools import lru_cache

from app.core.config import get_settings


@lru_cache(maxsize=1)
def _load_model(model_name: str, cache_dir: str):
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=model_name, cache_dir=cache_dir or None)


def local_embeddings(texts: list[str]) -> list[list[float]]:
    settings = get_settings()
    model = _load_model(settings.embedding_model, settings.embedding_cache_dir)
    return [[float(x) for x in vector] for vector in model.embed(texts)]
