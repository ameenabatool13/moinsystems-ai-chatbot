import hashlib
import math
import random
import time

from app.core.config import get_settings

BATCH_SIZE = 50
MAX_RETRIES = 3


class EmbeddingError(Exception):
    """Raised when embeddings cannot be generated or fail validation."""


def _fake_embedding(text: str, dim: int) -> list[float]:
    """Repeatable dummy vector for testing the pipeline. NOT meaningful for search."""
    seed = int(hashlib.sha256(text.encode("utf-8")).hexdigest(), 16)
    rng = random.Random(seed)
    vector = [rng.gauss(0, 1) for _ in range(dim)]
    norm = math.sqrt(sum(x * x for x in vector))
    return [x / norm for x in vector]


def _openai_embeddings(texts: list[str]) -> list[list[float]]:
    from openai import OpenAI

    settings = get_settings()
    if not settings.openai_api_key:
        raise EmbeddingError("OPENAI_API_KEY is not set in .env")

    client = OpenAI(api_key=settings.openai_api_key)
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.embeddings.create(
                model=settings.embedding_model, input=texts
            )
            return [item.embedding for item in response.data]
        except Exception as exc:
            if attempt == MAX_RETRIES:
                # Only the error type is reported, so nothing sensitive leaks
                raise EmbeddingError(
                    f"Embedding request failed: {type(exc).__name__}"
                ) from exc
            time.sleep(2**attempt)
    return []  # unreachable, keeps type checkers happy


def _local_embeddings(texts: list[str]) -> list[list[float]]:
    """In-process model (fastembed). No API key needed."""
    try:
        from app.rag.local_embeddings import local_embeddings

        return local_embeddings(texts)
    except ImportError as exc:
        raise EmbeddingError("fastembed is not installed. Run: pip install -r requirements.txt") from exc
    except Exception as exc:
        raise EmbeddingError(f"Local embedding failed: {type(exc).__name__}") from exc


def _validate(vectors: list[list[float]], expected_count: int, dim: int) -> None:
    if len(vectors) != expected_count:
        raise EmbeddingError(
            f"Expected {expected_count} embeddings, got {len(vectors)}"
        )
    for index, vector in enumerate(vectors):
        if not vector:
            raise EmbeddingError(f"Embedding {index} is empty")
        if len(vector) != dim:
            raise EmbeddingError(
                f"Embedding {index} has {len(vector)} dimensions, expected {dim}"
            )
        if any(math.isnan(x) for x in vector):
            raise EmbeddingError(f"Embedding {index} contains NaN values")


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Return one embedding per input text, in the same order."""
    if any(not t.strip() for t in texts):
        raise EmbeddingError("Cannot embed an empty text")

    settings = get_settings()
    dim = settings.embedding_dim
    result: list[list[float]] = []

    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start : start + BATCH_SIZE]
        if settings.embedding_provider == "fake":
            vectors = [_fake_embedding(t, dim) for t in batch]
        elif settings.embedding_provider == "local":
            vectors = _local_embeddings(batch)
        else:
            vectors = _openai_embeddings(batch)
        _validate(vectors, len(batch), dim)
        result.extend(vectors)

    return result