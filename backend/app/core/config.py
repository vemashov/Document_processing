from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env")


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class AppConfig:
    data_dir: Path
    max_upload_mb: int
    max_files_per_upload: int
    allowed_origins: tuple[str, ...]
    database_url: str = ""

    @classmethod
    def from_env(cls) -> "AppConfig":
        data_dir = Path(os.getenv("KA_DATA_DIR", ROOT_DIR / "data")).resolve()
        origins = tuple(
            origin.strip()
            for origin in os.getenv(
                "KA_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            ).split(",")
            if origin.strip()
        )
        return cls(
            data_dir=data_dir,
            max_upload_mb=max(1, _int_env("KA_MAX_UPLOAD_MB", 25)),
            max_files_per_upload=max(1, _int_env("KA_MAX_FILES_PER_UPLOAD", 10)),
            allowed_origins=origins,
            database_url=os.getenv("KA_DATABASE_URL", "postgresql+psycopg://ka:ka@localhost:5432/knowledge_assistant"),
        )

    @property
    def database_path(self) -> Path:
        return self.data_dir / "knowledge_assistant.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"


DEFAULT_SETTINGS: dict[str, object] = {
    "settings_version": 2,
    "llm_provider": os.getenv("KA_LLM_PROVIDER", "zai"),
    "llm_model": os.getenv("KA_LLM_MODEL", "glm-5.3-flash"),
    "llm_base_url": os.getenv("KA_LLM_BASE_URL", "https://api.z.ai/api/coding/paas/v4"),
    "temperature": float(os.getenv("KA_TEMPERATURE", "0.2")),
    "reasoning_effort": os.getenv("KA_REASONING_EFFORT", "low"),
    "thinking_enabled": os.getenv("KA_THINKING_ENABLED", "true").lower() == "true",
    "embedding_provider": os.getenv("KA_EMBEDDING_PROVIDER", "local"),
    "embedding_model": os.getenv("KA_EMBEDDING_MODEL", "intfloat/multilingual-e5-small"),
    "embedding_base_url": os.getenv("KA_EMBEDDING_BASE_URL", "https://api.openai.com/v1"),
    "retrieval_top_k": 6,
    "similarity_threshold": 0.8,
    "chunk_size": 1200,
    "chunk_overlap": 180,
    "max_context_chars": 12000,
    "max_answer_tokens": 1200,
    "history_messages": 6,
    "request_timeout_seconds": 120,
}

SECRET_ENV_VARS = {
    "openai": "KA_OPENAI_API_KEY",
    "openai_llm": "KA_LLM_API_KEY",
    "openai_embedding": "KA_EMBEDDING_API_KEY",
}


def api_key_for(provider: str, kind: str) -> str | None:
    if provider == "zai":
        return os.getenv("KA_ZAI_API_KEY") or os.getenv("KA_LLM_API_KEY")
    if provider == "kimi":
        return os.getenv("KA_KIMI_API_KEY") or os.getenv("KA_LLM_API_KEY")
    if provider == "openai":
        specific = os.getenv(f"KA_{kind.upper()}_API_KEY")
        return specific or os.getenv("KA_OPENAI_API_KEY")
    return None
