"""Pydantic request/response schemas."""
from __future__ import annotations

from pydantic import BaseModel


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str
    model: str | None = None
    use_rag: bool = True
    use_web: bool = False


class RenameRequest(BaseModel):
    title: str


class UrlIngestRequest(BaseModel):
    url: str


class ConversationOut(BaseModel):
    id: str
    title: str
    model: str | None = None
    created_at: float
    updated_at: float


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    sources: list[dict] = []
    created_at: float


class DocumentOut(BaseModel):
    id: str
    name: str
    source_type: str
    size_bytes: int
    num_chunks: int
    status: str
    error: str | None = None
    created_at: float
