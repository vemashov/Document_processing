from __future__ import annotations

import numpy as np
import pytest

from app.providers.gateway import ModelGateway


class FakeLocalModel:
    def __init__(self):
        self.inputs = []

    def encode(self, texts, **kwargs):
        self.inputs.extend(texts)
        assert kwargs["normalize_embeddings"] is True
        return np.asarray([[1.0, 0.0] for _ in texts], dtype=np.float32)


@pytest.mark.asyncio
async def test_local_e5_uses_query_and_passage_prefixes(monkeypatch):
    model = FakeLocalModel()
    monkeypatch.setattr("app.providers.gateway._get_local_model", lambda name: model)
    settings = {
        "embedding_provider": "local",
        "embedding_model": "intfloat/multilingual-e5-small",
        "embedding_base_url": "http://unused",
        "request_timeout_seconds": 10,
    }
    gateway = ModelGateway(settings)
    documents = await gateway.embed(["Политика возврата"], task="document")
    questions = await gateway.embed(["Какой срок?"], task="query")
    assert documents == [[1.0, 0.0]]
    assert questions == [[1.0, 0.0]]
    assert model.inputs == ["passage: Политика возврата", "query: Какой срок?"]
    assert "готова" in await gateway.check_connection("embedding")
    assert model.inputs[-1] == "query: Connection check"


class FakeResponse:
    def json(self):
        return {"choices": [{"message": {"content": "Ответ [1]"}}], "usage": {}}

    def raise_for_status(self):
        pass


class FakeClient:
    def __init__(self):
        self.payload = None

    async def post(self, url, json, headers):
        self.payload = json
        return FakeResponse()


@pytest.mark.asyncio
async def test_kimi_uses_k3_request_parameters():
    client = FakeClient()
    gateway = ModelGateway(
        {
            "llm_provider": "kimi",
            "llm_model": "kimi-k3",
            "llm_base_url": "https://api.moonshot.ai/v1",
            "max_answer_tokens": 700,
            "request_timeout_seconds": 10,
        },
        client=client,
    )
    result = await gateway.generate([{"role": "user", "content": "Вопрос"}])
    assert result.text == "Ответ [1]"
    assert client.payload["reasoning_effort"] == "low"
    assert client.payload["max_completion_tokens"] == 700
    assert "temperature" not in client.payload
    assert "max_tokens" not in client.payload


@pytest.mark.asyncio
async def test_zai_uses_glm_parameters_and_forced_thinking():
    client = FakeClient()
    gateway = ModelGateway(
        {
            "llm_provider": "zai",
            "llm_model": "glm-5.3-flash",
            "llm_base_url": "https://api.z.ai/api/coding/paas/v4",
            "temperature": 0.2,
            "thinking_enabled": False,
            "reasoning_effort": "low",
            "max_answer_tokens": 1200,
            "request_timeout_seconds": 10,
        },
        client=client,
    )
    await gateway.generate([{"role": "user", "content": "Вопрос"}])
    assert client.payload["temperature"] == 0.2
    assert client.payload["max_tokens"] == 1200
    assert client.payload["thinking"] == {"type": "enabled"}
    assert client.payload["reasoning_effort"] == "low"
    assert "max_completion_tokens" not in client.payload


@pytest.mark.asyncio
async def test_zai_46_can_disable_thinking_without_effort():
    client = FakeClient()
    gateway = ModelGateway(
        {
            "llm_provider": "zai",
            "llm_model": "glm-4.6",
            "llm_base_url": "https://api.z.ai/api/coding/paas/v4",
            "temperature": 0.2,
            "thinking_enabled": False,
            "reasoning_effort": "max",
            "max_answer_tokens": 1200,
            "request_timeout_seconds": 10,
        },
        client=client,
    )
    await gateway.generate([{"role": "user", "content": "Вопрос"}])
    assert client.payload["thinking"] == {"type": "disabled"}
    assert "reasoning_effort" not in client.payload
