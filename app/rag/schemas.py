from pydantic import BaseModel, field_validator


class KnowledgeRecord(BaseModel):
    id: str
    title: str
    category: str
    tags: list[str]
    intents: list[str]
    text: str
    metadata: dict

    @field_validator("id", "title", "category", "text")
    @classmethod
    def must_not_be_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value