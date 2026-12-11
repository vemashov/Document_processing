from __future__ import annotations

import asyncio
import math
import os
import re
import threading
from dataclasses import dataclass
from typing import Any

import httpx

from ..core.config import ROOT_DIR, api_key_for


_LOCAL_MODELS: dict[str, Any] = {}
_LOCAL_MODEL_LOCK = threading.Lock()
_LOCAL_ENCODE_LOCK = threading.Lock()


def _get_local_model(model_name: str) -> Any:
    with _LOCAL_MODEL_LOCK:
        if model_name not in _LOCAL_MODELS:
            from sentence_transformers import SentenceTransformer

            cache_dir = os.getenv("KA_MODELS_DIR", str(ROOT_DIR / "data" / "models"))
            device = os.getenv("KA_EMBEDDING_DEVICE", "cpu")
            _LOCAL_MODELS[model_name] = SentenceTransformer(
                model_name,
                cache_folder=cache_dir,
                device=device,
            )
        return _LOCAL_MODELS[model_name]


def _encode_local(model_name: str, texts: list[str], task: str) -> list[list[float]]:
    model = _get_local_model(model_name)
    if "e5" in model_name.lower():
        prefix = "query: " if task == "query" else "passage: "
        texts = [prefix + text for text in texts]
    with _LOCAL_ENCODE_LOCK:
        vectors = model.encode(
            texts,
            batch_size=16,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
    return vectors.tolist()


class ProviderError(RuntimeError):
    pass


def safe_error(message: object) -> str:
    text = str(message)[:1000]
    for name in ("KA_ZAI_API_KEY", "KA_KIMI_API_KEY", "KA_OPENAI_API_KEY", "KA_LLM_API_KEY", "KA_EMBEDDING_API_KEY"):
        value = os.getenv(name)
        if value:
            text = text.replace(value, "[секрет скрыт]")
    return re.sub(r"(?i)(bearer\s+)[^\s,]+", r"\1[секрет скрыт]", text)


@dataclass
class GenerationResult:
    text: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost: float | None = None


@dataclass
class ModelGateway:
    settings: dict[str, Any]
    client: httpx.AsyncClient | None = None

    async def _client(self) -> httpx.AsyncClient:
        if self.client is None:
            self.client = httpx.AsyncClient(
                timeout=httpx.Timeout(float(self.settings["request_timeout_seconds"]))
            )
        return self.client

    async def close(self) -> None:
        if self.client is not None:
            await self.client.aclose()
            self.client = None

    def _request_options(self, kind: str) -> tuple[str, str, dict[str, str]]:
        provider = str(self.settings[f"{kind}_provider"])
        base_url = str(self.settings[f"{kind}_base_url"]).rstrip("/")
        headers = {}
        key = api_key_for(provider, kind)
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return provider, base_url, headers

    @staticmethod
    def _validate_embeddings(value: Any) -> list[list[float]]:
        if not isinstance(value, list) or not value:
            raise ProviderError("Провайдер вернул пустой набор embeddings")
        dimensions = len(value[0]) if isinstance(value[0], list) else 0
        if not dimensions:
            raise ProviderError("Провайдер вернул embedding неверного формата")
        result: list[list[float]] = []
        for vector in value:
            if len(vector) != dimensions:
                raise ProviderError("Провайдер вернул embeddings разной размерности")
            numbers = [float(item) for item in vector]
            if not all(math.isfinite(item) for item in numbers):
                raise ProviderError("Embedding содержит некорректные числа")
            result.append(numbers)
        return result

    async def embed(self, texts: list[str], *, task: str = "document") -> list[list[float]]:
        if not texts:
            return []
        provider, base_url, headers = self._request_options("embedding")
        model = str(self.settings["embedding_model"])
        if provider == "local":
            try:
                vectors = await asyncio.to_thread(_encode_local, model, texts, task)
                return self._validate_embeddings(vectors)
            except ProviderError:
                raise
            except ImportError as error:
                raise ProviderError(
                    "Не установлен sentence-transformers. Выполните pip install -r backend/requirements.txt"
                ) from error
            except Exception as error:
                raise ProviderError(
                    "Не удалось загрузить локальную embedding-модель. "
                    "Проверьте интернет при первом запуске и свободное место на диске."
                ) from error
        try:
            client = await self._client()
            response = await client.post(
                f"{base_url}/embeddings",
                json={"model": model, "input": texts},
                headers=headers,
            )
            response.raise_for_status()
            payload = response.json().get("data", [])
            payload = sorted(payload, key=lambda item: item.get("index", 0))
            vectors = [item.get("embedding") for item in payload]
            result = self._validate_embeddings(vectors)
            if len(result) != len(texts):
                raise ProviderError("Количество embeddings не совпадает с числом фрагментов")
            return result
        except ProviderError:
            raise
        except httpx.TimeoutException as error:
            raise ProviderError("Провайдер embeddings не ответил вовремя") from error
        except httpx.HTTPStatusError as error:
            raise ProviderError(
                f"Провайдер embeddings вернул HTTP {error.response.status_code}. "
                "Проверьте модель, URL и серверный API-ключ."
            ) from error
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as error:
            raise ProviderError(
                "Не удалось получить embeddings. Проверьте соединение и настройки модели."
            ) from error

    async def generate(
        self, messages: list[dict[str, str]], *, max_tokens: int | None = None
    ) -> GenerationResult:
        provider, base_url, headers = self._request_options("llm")
        model = str(self.settings["llm_model"])
        max_tokens = max_tokens or int(self.settings["max_answer_tokens"])
        try:
            client = await self._client()
            request_payload: dict[str, Any] = {"model": model, "messages": messages}
            if provider == "kimi":
                request_payload["reasoning_effort"] = self.settings.get("reasoning_effort", "low")
                request_payload["max_completion_tokens"] = max_tokens
            elif provider == "zai":
                model_match = re.match(r"glm-(\d+)(?:\.(\d+))?", model.lower())
                major = int(model_match.group(1)) if model_match else 0
                minor = int(model_match.group(2) or 0) if model_match else 0
                forced_thinking = (major, minor) in {(5, 3), (5, 4)}
                thinking_enabled = bool(self.settings.get("thinking_enabled", True)) or forced_thinking
                request_payload["temperature"] = float(self.settings.get("temperature", 0.2))
                request_payload["max_tokens"] = max_tokens
                request_payload["thinking"] = {"type": "enabled" if thinking_enabled else "disabled"}
                if thinking_enabled and (major > 5 or (major == 5 and minor >= 2)):
                    request_payload["reasoning_effort"] = self.settings.get("reasoning_effort", "low")
            else:
                request_payload["temperature"] = float(self.settings.get("temperature", 0.2))
                request_payload["max_tokens"] = max_tokens
            response = await client.post(
                f"{base_url}/chat/completions",
                json=request_payload,
                headers=headers,
            )
            response.raise_for_status()
            payload = response.json()
            text = payload["choices"][0]["message"]["content"]
            usage = payload.get("usage", {})
            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")
            cost = usage.get("cost", payload.get("cost"))
            if not isinstance(text, str) or not text.strip():
                raise ProviderError("LLM вернула пустой ответ")
            return GenerationResult(
                text=text.strip(),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost=cost,
            )
        except ProviderError:
            raise
        except httpx.TimeoutException as error:
            raise ProviderError("LLM не ответила вовремя") from error
        except httpx.HTTPStatusError as error:
            raise ProviderError(
                f"LLM вернула HTTP {error.response.status_code}. "
                "Проверьте модель, URL и серверный API-ключ."
            ) from error
        except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as error:
            raise ProviderError(
                "Не удалось получить ответ LLM. Проверьте соединение и настройки модели."
            ) from error

    async def check_connection(self, kind: str) -> str:
        provider, base_url, headers = self._request_options(kind)
        model = str(self.settings[f"{kind}_model"])
        if provider == "local":
            await self.embed(["Connection check"], task="query")
            return f"Локальная модель готова: {model}"
        try:
            client = await self._client()
            if not api_key_for(provider, kind):
                if provider in {"kimi", "zai"}:
                    expected = f"KA_{provider.upper()}_API_KEY или KA_LLM_API_KEY"
                else:
                    expected = f"KA_{kind.upper()}_API_KEY или KA_OPENAI_API_KEY"
                raise ProviderError(f"Задайте серверную переменную {expected}")
            response = await client.get(f"{base_url}/models", headers=headers)
            response.raise_for_status()
            return f"Соединение установлено, модель: {model}"
        except ProviderError:
            raise
        except httpx.HTTPStatusError as error:
            raise ProviderError(
                f"Проверка соединения: HTTP {error.response.status_code}"
            ) from error
        except (httpx.HTTPError, ValueError, TypeError) as error:
            raise ProviderError("Не удалось подключиться к провайдеру") from error
