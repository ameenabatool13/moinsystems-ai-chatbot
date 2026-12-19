
import math

from app.core.config import get_settings
from app.rag.embeddings import embed_texts


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / (
        math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    )


settings = get_settings()
print("Provider:", settings.embedding_provider, "| model:", settings.embedding_model)

texts = [
    "We build custom software and AI chatbots.",
    "MoinSystems develops bespoke software and AI assistants.",
    "The weather is sunny in Lisbon today.",
]
vectors = embed_texts(texts)

print("Vectors:", len(vectors), "| dimensions:", len(vectors[0]))
print("Similar sentences:  ", round(cosine(vectors[0], vectors[1]), 3))
print("Unrelated sentences:", round(cosine(vectors[0], vectors[2]), 3))
print("Same text, same vector:", embed_texts([texts[0]])[0] == vectors[0])