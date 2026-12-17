from __future__ import annotations

from psycopg.types.json import Jsonb

from ..core.config import DEFAULT_SETTINGS
from ..core.database import Database


class SettingsRepository:
    def __init__(self, database: Database):
        self.database = database

    def ensure_defaults(self) -> None:
        self.database.execute(
            "INSERT INTO app_settings(id, values_json) VALUES(1, ?) ON CONFLICT(id) DO NOTHING",
            (Jsonb(dict(DEFAULT_SETTINGS)),),
        )

    def get(self) -> dict[str, object]:
        row = self.database.fetch_one("SELECT values_json FROM app_settings WHERE id = 1")
        stored = row["values_json"] if row else {}
        values = {**DEFAULT_SETTINGS, **stored}
        if int(stored.get("settings_version", 1)) < 2:
            if stored.get("llm_provider") == "ollama":
                for key in ("llm_provider", "llm_model", "llm_base_url", "temperature", "reasoning_effort", "thinking_enabled", "max_answer_tokens"):
                    values[key] = DEFAULT_SETTINGS[key]
            if stored.get("embedding_provider") == "ollama":
                for key in ("embedding_provider", "embedding_model", "embedding_base_url"):
                    values[key] = DEFAULT_SETTINGS[key]
            if values["similarity_threshold"] == 0.25:
                values["similarity_threshold"] = DEFAULT_SETTINGS["similarity_threshold"]
            values["settings_version"] = 2
            self.save(values)
        return values

    def save(self, values: dict[str, object]) -> None:
        self.database.execute(
            "INSERT INTO app_settings(id, values_json) VALUES(1, ?) "
            "ON CONFLICT(id) DO UPDATE SET values_json = excluded.values_json",
            (Jsonb(values),),
        )
