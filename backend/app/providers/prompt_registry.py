from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

from ..core.config import ROOT_DIR


@dataclass(frozen=True)
class PromptSpec:
    id: str
    version: int
    template: str
    hash: str


class PromptRegistry:
    def __init__(self, directory: Path | None = None):
        self.directory = directory or Path(os.getenv("KA_PROMPTS_DIR", ROOT_DIR / "prompts"))
        self._cache: dict[tuple[str, int], PromptSpec] = {}

    def get(self, prompt_id: str, version: int | None = None) -> PromptSpec:
        raw_version = version or os.getenv(f"KA_{prompt_id.upper().replace('.', '_')}_VERSION")
        selected = int(raw_version) if raw_version else None
        key = (prompt_id, selected)
        if key in self._cache:
            return self._cache[key]
        path = self.directory / f"{prompt_id.replace('.', '_')}.json"
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if selected is None:
                record = max(payload["versions"], key=lambda item: int(item["version"]))
            else:
                record = next(item for item in payload["versions"] if int(item["version"]) == selected)
        except FileNotFoundError as error:
            raise RuntimeError(f"Prompt registry file not found: {path}") from error
        except (KeyError, TypeError, ValueError, StopIteration) as error:
            raise RuntimeError(f"Prompt {prompt_id} version {selected} not found in {path}") from error
        selected = int(record["version"])
        spec = PromptSpec(
            id=prompt_id,
            version=selected,
            template=record["template"],
            hash=hashlib.sha256(record["template"].encode("utf-8")).hexdigest(),
        )
        self._cache[(prompt_id, selected)] = spec
        return spec

    def get_many(self, prompt_ids: tuple[str, ...]) -> dict[str, PromptSpec]:
        return {prompt_id: self.get(prompt_id) for prompt_id in prompt_ids}
