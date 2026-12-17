from __future__ import annotations

import pytest

from app.core.config import AppConfig
from app.core.database import Database


def test_database_url_is_required(tmp_path, monkeypatch):
    monkeypatch.delenv("KA_DATABASE_URL", raising=False)
    monkeypatch.delenv("KA_TEST_DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="KA_DATABASE_URL is required"):
        Database(tmp_path / "archive.key")


def test_no_localhost_default(monkeypatch):
    monkeypatch.delenv("KA_DATABASE_URL", raising=False)
    assert AppConfig.from_env().database_url == ""


def test_non_postgres_url_is_rejected(tmp_path, monkeypatch):
    monkeypatch.delenv("KA_TEST_DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="PostgreSQL"):
        Database(tmp_path / "archive.key", "sqlite:///archive.key")
