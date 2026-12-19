from app.core.config import get_settings

settings = get_settings()
print("top_k:", settings.retrieval_top_k)
print("min_score:", settings.retrieval_min_score)