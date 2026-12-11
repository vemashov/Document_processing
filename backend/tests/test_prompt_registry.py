from __future__ import annotations

import json

import pytest

from app.providers.prompt_registry import PromptRegistry


def test_registry_selects_explicit_version_and_latest(tmp_path):
    payload = {
        "id": "rag.answer",
        "versions": [
            {"version": 1, "template": "First"},
            {"version": 2, "template": "Second"},
        ],
    }
    (tmp_path / "rag_answer.json").write_text(json.dumps(payload), encoding="utf-8")
    registry = PromptRegistry(tmp_path)
    assert registry.get("rag.answer", 1).template == "First"
    assert registry.get("rag.answer", 2).template == "Second"
    assert registry.get("rag.answer").template == "Second"
    assert registry.get("rag.answer", 1).hash != registry.get("rag.answer", 2).hash


def test_registry_rejects_unknown_version(tmp_path):
    (tmp_path / "rag_answer.json").write_text('{"versions":[{"version":1,"template":"First"}]}', encoding="utf-8")
    with pytest.raises(RuntimeError, match="not found"):
        PromptRegistry(tmp_path).get("rag.answer", 99)


def test_production_prompts_have_metadata():
    registry = PromptRegistry()
    answer = registry.get("rag.answer")
    rewrite = registry.get("rag.rewrite")
    assert answer.id == "rag.answer"
    assert answer.version == 1
    assert len(answer.hash) == 64
    assert "Knowledge Assistant" in answer.template
    assert "самостоятельный поисковый запрос" in rewrite.template
