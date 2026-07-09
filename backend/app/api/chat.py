"""Chat endpoint with server-sent events streaming and RAG."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.core.config import settings
from app.core.db import db
from app.models.schemas import ChatRequest
from app.services import rag
from app.services.ollama_client import ollama

router = APIRouter(prefix="/api", tags=["chat"])


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat")
async def chat(req: ChatRequest):
    message = req.message.strip()
    if not message:
        raise HTTPException(400, "Empty message")

    model = req.model or settings.chat_model

    # Ensure conversation exists
    conv = db.get_conversation(req.conversation_id) if req.conversation_id else None
    if conv is None:
        title = message[:60] + ("…" if len(message) > 60 else "")
        conv = db.create_conversation(title=title, model=model)
    conversation_id = conv["id"]

    history = db.get_messages(conversation_id)
    db.add_message(conversation_id, "user", message)

    # Retrieval
    sources: list[dict] = []
    context = ""
    if req.use_rag:
        try:
            hits = await rag.retrieve(message)
            context, sources = rag.build_context_block(hits)
        except Exception:  # noqa: BLE001 - retrieval must never break chat
            context, sources = "", []

    messages = rag.build_messages(history, message, context)

    async def event_stream():
        # First, tell client which conversation & sources
        yield _sse("meta", {"conversation_id": conversation_id, "sources": sources, "model": model})
        collected: list[str] = []
        try:
            async for token in ollama.chat_stream(messages, model=model):
                collected.append(token)
                yield _sse("token", {"content": token})
        except Exception as exc:  # noqa: BLE001
            yield _sse("error", {"message": str(exc)})
        answer = "".join(collected).strip()
        if answer:
            db.add_message(conversation_id, "assistant", answer, sources=sources)
            db.touch_conversation(conversation_id, model=model)
        yield _sse("done", {"conversation_id": conversation_id})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
