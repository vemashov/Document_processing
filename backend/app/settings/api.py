from __future__ import annotations

import os
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request

from ..core.config import DEFAULT_SETTINGS
from ..providers.gateway import ModelGateway, ProviderError, safe_error
from ..core.schemas import SettingsUpdate


router = APIRouter(prefix="/settings", tags=["settings"])


def public_settings(values: dict) -> dict:
    if values["llm_provider"] in {"kimi", "zai"}:
        provider = str(values["llm_provider"]).upper()
        llm_secret = os.getenv(f"KA_{provider}_API_KEY") or os.getenv("KA_LLM_API_KEY")
    else:
        llm_secret = os.getenv("KA_LLM_API_KEY") or os.getenv("KA_OPENAI_API_KEY")
    return {
        **values,
        "secrets": {
            "llm": bool(llm_secret),
            "embedding": bool(
                os.getenv("KA_EMBEDDING_API_KEY") or os.getenv("KA_OPENAI_API_KEY")
            ),
        },
    }


@router.get("")
def get_settings(request: Request) -> dict:
    return public_settings(request.app.state.database.get_settings())


@router.put("")
def update_settings(settings: SettingsUpdate, request: Request) -> dict:
    values = {**settings.model_dump(), "settings_version": 2}
    request.app.state.database.save_settings(values)
    return public_settings(values)


@router.post("/reset")
def reset_settings(request: Request) -> dict:
    values = dict(DEFAULT_SETTINGS)
    request.app.state.database.save_settings(values)
    return public_settings(values)


@router.post("/test")
async def test_connection(
    request: Request, kind: Literal["llm", "embedding"] = Query(...)
) -> dict:
    gateway = ModelGateway(request.app.state.database.get_settings())
    try:
        message = await gateway.check_connection(kind)
        return {"ok": True, "message": message}
    except ProviderError as error:
        return {"ok": False, "message": safe_error(error)}
    finally:
        await gateway.close()
