"""Chat endpoint with SSE streaming, RAG, and optional web-agent mode."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.core.config import settings
from app.core.db import db
from app.models.schemas import ChatRequest
from app.services import agent, rag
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

    conv = db.get_conversation(req.conversation_id) if req.conversation_id else None
    if conv is None:
        title = message[:60] + ("…" if len(message) > 60 else "")
        conv = db.create_conversation(title=title, model=model)
    conversation_id = conv["id"]

    history = db.get_messages(conversation_id)
    db.add_message(conversation_id, "user", message)

    doc_sources: list[dict] = []
    context = ""
    if req.use_rag:
        try:
            hits = await rag.retrieve(message)
            context, doc_sources = rag.build_context_block(hits)
        except Exception:  # noqa: BLE001
            context, doc_sources = "", []

    # ---------------- Agent (web) mode ----------------
    if req.use_web:
        base_messages = [
            {"role": m["role"], "content": m["content"]}
            for m in history
            if m["role"] in ("user", "assistant")
        ]
        base_messages.append({"role": "user", "content": message})

        async def agent_stream():
            yield _sse("meta", {"conversation_id": conversation_id, "sources": doc_sources, "model": model})
            collected: list[str] = []
            web_sources: list[dict] = []
            try:
                async for ev in agent.run_agent(base_messages, model=model, doc_context=context):
                    etype = ev.get("type")
                    if etype == "tool_call":
                        yield _sse("tool_call", {"name": ev["name"], "arguments": ev["arguments"]})
                    elif etype == "tool_result":
                        yield _sse("tool_result", {"name": ev["name"], "payload": ev["payload"]})
                    elif etype == "sources":
                        web_sources = ev["sources"]
                        yield _sse("web_sources", {"sources": web_sources})
                    elif etype == "token":
                        collected.append(ev["content"])
                        yield _sse("token", {"content": ev["content"]})
                    elif etype == "error":
                        yield _sse("error", {"message": ev["message"]})
            except Exception as exc:  # noqa: BLE001
                yield _sse("error", {"message": str(exc)})

            answer = "".join(collected).strip()
            if answer:
                all_sources = doc_sources + [
                    {"index": i + 1, "document_name": s.get("title") or s.get("url"),
                     "url": s.get("url"), "snippet": "", "score": None}
                    for i, s in enumerate(web_sources)
                ]
                db.add_message(conversation_id, "assistant", answer, sources=all_sources)
                db.touch_conversation(conversation_id, model=model)
            yield _sse("done", {"conversation_id": conversation_id})

        return StreamingResponse(
            agent_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---------------- Simple RAG / plain chat mode ----------------
    messages = rag.build_messages(history, message, context)

    async def event_stream():
        yield _sse("meta", {"conversation_id": conversation_id, "sources": doc_sources, "model": model})
        collected: list[str] = []
        try:
            async for token in ollama.chat_stream(messages, model=model):
                collected.append(token)
                yield _sse("token", {"content": token})
        except Exception as exc:  # noqa: BLE001
            yield _sse("error", {"message": str(exc)})
        answer = "".join(collected).strip()
        if answer:
            db.add_message(conversation_id, "assistant", answer, sources=doc_sources)
            db.touch_conversation(conversation_id, model=model)
        yield _sse("done", {"conversation_id": conversation_id})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
