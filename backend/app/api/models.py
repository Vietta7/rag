"""Model listing endpoint (proxies Ollama tags)."""
from __future__ import annotations

from fastapi import APIRouter

from app.core.config import settings
from app.services.ollama_client import ollama

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("")
async def list_models():
    try:
        models = await ollama.list_models()
    except Exception:  # noqa: BLE001
        models = []
    names = [m.get("name") for m in models if m.get("name")]
    # Exclude the embedding model from chat choices
    chat_models = [n for n in names if n != settings.embed_model]
    return {
        "models": chat_models or [settings.chat_model],
        "default": settings.chat_model,
        "embed_model": settings.embed_model,
    }
