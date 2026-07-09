"""FastAPI application entrypoint."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api import chat, conversations, documents, models, config

app = FastAPI(title="Local ChatGPT + RAG", version="1.0.0")

origins = ["*"] if settings.cors_origins == "*" else settings.cors_origins.split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(documents.router)
app.include_router(models.router)
app.include_router(config.router)


@app.get("/api/health")
async def health():
    from app.services.vector_store import vector_store

    try:
        chunks = vector_store.count()
        qdrant_ok = True
    except Exception:  # noqa: BLE001
        chunks = 0
        qdrant_ok = False
    return {
        "status": "ok",
        "qdrant": qdrant_ok,
        "indexed_chunks": chunks,
        "chat_model": settings.chat_model,
        "embed_model": settings.embed_model,
    }


@app.get("/")
async def root():
    return {"service": "Local ChatGPT + RAG", "docs": "/docs", "health": "/api/health"}