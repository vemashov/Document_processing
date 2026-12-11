from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class SettingsUpdate(BaseModel):
    llm_provider: Literal["zai", "kimi", "openai"]
    llm_model: str = Field(min_length=1, max_length=200)
    llm_base_url: str = Field(min_length=1, max_length=500)
    temperature: float = Field(ge=0, le=2)
    reasoning_effort: Literal["low", "high", "max"]
    thinking_enabled: bool
    embedding_provider: Literal["local", "openai"]
    embedding_model: str = Field(min_length=1, max_length=200)
    embedding_base_url: str = Field(min_length=1, max_length=500)
    retrieval_top_k: int = Field(ge=1, le=20)
    similarity_threshold: float = Field(ge=-1.0, le=1.0)
    chunk_size: int = Field(ge=200, le=8000)
    chunk_overlap: int = Field(ge=0, le=2000)
    max_context_chars: int = Field(ge=1000, le=60000)
    max_answer_tokens: int = Field(ge=100, le=4000)
    history_messages: int = Field(ge=0, le=20)
    request_timeout_seconds: int = Field(ge=10, le=600)

    @field_validator("llm_model", "embedding_model", "llm_base_url", "embedding_base_url")
    @classmethod
    def strip_strings(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def validate_overlap(self) -> "SettingsUpdate":
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("Перекрытие должно быть меньше размера фрагмента")
        return self


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    document_ids: list[str] = Field(default_factory=list, max_length=100)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    document_ids: list[str] | None = Field(default=None, max_length=100)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=12000)
    document_ids: list[str] | None = Field(default=None, max_length=100)

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Введите вопрос")
        return value


class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    reasons: list[
        Literal[
            "incorrect",
            "document_not_found",
            "wrong_source",
            "incomplete",
            "off_topic",
            "hallucination",
        ]
    ] = Field(default_factory=list, max_length=6)
    comment: str | None = Field(default=None, max_length=4000)


class DuplicateResolution(BaseModel):
    action: Literal["new_version", "replace", "cancel"]
    existing_document_id: str
