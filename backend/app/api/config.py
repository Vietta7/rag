"""App configuration endpoint."""
from __future__ import annotations

from fastapi import APIRouter

from app.core.config import settings

router = APIRouter(prefix="/api/config", tags=["config"])


@router.get("")
def get_config():
    return {
        "name": "RAG App",
        "version": "1.0.0",
        "default_model": settings.chat_model,
        "embed_model": settings.embed_model,
        "features": {
            "rag": True,
            "web_agent": True,
            "documents": True,
        },
    }