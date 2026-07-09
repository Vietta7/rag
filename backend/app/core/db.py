"""SQLite persistence for conversations, messages and documents metadata."""
from __future__ import annotations

import sqlite3
import json
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.core.config import settings


def _now() -> float:
    return time.time()


def new_id() -> str:
    return uuid.uuid4().hex


class Database:
    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._init_schema()

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL;")
        c.execute("PRAGMA foreign_keys=ON;")
        try:
            yield c
            c.commit()
        finally:
            c.close()

    def _init_schema(self) -> None:
        with self.conn() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT 'New chat',
                    model TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    sources TEXT,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    size_bytes INTEGER DEFAULT 0,
                    num_chunks INTEGER DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'processing',
                    error TEXT,
                    created_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);
                """
            )

    # ---------------- Conversations ----------------
    def create_conversation(self, title: str = "New chat", model: str | None = None) -> dict[str, Any]:
        cid = new_id()
        ts = _now()
        with self.conn() as c:
            c.execute(
                "INSERT INTO conversations (id, title, model, created_at, updated_at) VALUES (?,?,?,?,?)",
                (cid, title, model, ts, ts),
            )
        return self.get_conversation(cid)

    def list_conversations(self) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute(
                "SELECT * FROM conversations ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_conversation(self, cid: str) -> dict[str, Any] | None:
        with self.conn() as c:
            row = c.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
        return dict(row) if row else None

    def rename_conversation(self, cid: str, title: str) -> None:
        with self.conn() as c:
            c.execute(
                "UPDATE conversations SET title=?, updated_at=? WHERE id=?",
                (title, _now(), cid),
            )

    def touch_conversation(self, cid: str, model: str | None = None) -> None:
        with self.conn() as c:
            if model:
                c.execute(
                    "UPDATE conversations SET updated_at=?, model=? WHERE id=?",
                    (_now(), model, cid),
                )
            else:
                c.execute(
                    "UPDATE conversations SET updated_at=? WHERE id=?", (_now(), cid)
                )

    def delete_conversation(self, cid: str) -> None:
        with self.conn() as c:
            c.execute("DELETE FROM conversations WHERE id=?", (cid,))

    # ---------------- Messages ----------------
    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        sources: list[dict] | None = None,
    ) -> dict[str, Any]:
        mid = new_id()
        ts = _now()
        with self.conn() as c:
            c.execute(
                "INSERT INTO messages (id, conversation_id, role, content, sources, created_at) VALUES (?,?,?,?,?,?)",
                (mid, conversation_id, role, content, json.dumps(sources) if sources else None, ts),
            )
        self.touch_conversation(conversation_id)
        return {
            "id": mid,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "sources": sources or [],
            "created_at": ts,
        }

    def get_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute(
                "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at ASC",
                (conversation_id,),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["sources"] = json.loads(d["sources"]) if d["sources"] else []
            out.append(d)
        return out

    # ---------------- Documents ----------------
    def create_document(self, name: str, source_type: str, size_bytes: int = 0) -> dict[str, Any]:
        did = new_id()
        ts = _now()
        with self.conn() as c:
            c.execute(
                "INSERT INTO documents (id, name, source_type, size_bytes, status, created_at) VALUES (?,?,?,?,?,?)",
                (did, name, source_type, size_bytes, "processing", ts),
            )
        return self.get_document(did)

    def update_document(self, did: str, **fields: Any) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k}=?" for k in fields)
        vals = list(fields.values()) + [did]
        with self.conn() as c:
            c.execute(f"UPDATE documents SET {cols} WHERE id=?", vals)

    def get_document(self, did: str) -> dict[str, Any] | None:
        with self.conn() as c:
            row = c.execute("SELECT * FROM documents WHERE id=?", (did,)).fetchone()
        return dict(row) if row else None

    def list_documents(self) -> list[dict[str, Any]]:
        with self.conn() as c:
            rows = c.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def delete_document(self, did: str) -> None:
        with self.conn() as c:
            c.execute("DELETE FROM documents WHERE id=?", (did,))


db = Database(settings.sqlite_path)
