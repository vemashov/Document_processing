from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config


BACKEND_DIR = Path(__file__).resolve().parents[2]


def upgrade_database(url: str, schema: str | None = None) -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["schema"] = schema
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
