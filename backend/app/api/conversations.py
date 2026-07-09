"""Conversation & message management endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.core.db import db
from app.models.schemas import RenameRequest

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("")
def list_conversations():
    return db.list_conversations()


@router.post("")
def create_conversation():
    return db.create_conversation()


@router.get("/{conversation_id}")
def get_conversation(conversation_id: str):
    conv = db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    conv["messages"] = db.get_messages(conversation_id)
    return conv


@router.patch("/{conversation_id}")
def rename_conversation(conversation_id: str, req: RenameRequest):
    if not db.get_conversation(conversation_id):
        raise HTTPException(404, "Conversation not found")
    db.rename_conversation(conversation_id, req.title.strip() or "New chat")
    return db.get_conversation(conversation_id)


@router.delete("/{conversation_id}")
def delete_conversation(conversation_id: str):
    if not db.get_conversation(conversation_id):
        raise HTTPException(404, "Conversation not found")
    db.delete_conversation(conversation_id)
    return {"ok": True}
