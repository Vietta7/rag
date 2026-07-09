"""Document upload, URL ingestion, listing and deletion endpoints."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.core.config import settings
from app.core.db import db
from app.models.schemas import UrlIngestRequest
from app.services import rag
from app.services.vector_store import vector_store

router = APIRouter(prefix="/api/documents", tags=["documents"])

Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)


async def _process_file(document_id: str, path: str, filename: str):
    try:
        n = await rag.ingest_file(document_id, path, filename)
        db.update_document(document_id, status="ready", num_chunks=n, error=None)
    except Exception as exc:  # noqa: BLE001
        db.update_document(document_id, status="error", error=str(exc))


async def _process_url(document_id: str, url: str):
    try:
        title, n = await rag.ingest_url(document_id, url)
        db.update_document(document_id, status="ready", num_chunks=n, name=title, error=None)
    except Exception as exc:  # noqa: BLE001
        db.update_document(document_id, status="error", error=str(exc))


@router.get("")
def list_documents():
    return db.list_documents()


@router.post("/upload")
async def upload_document(background: BackgroundTasks, file: UploadFile = File(...)):
    filename = file.filename or "upload"
    contents = await file.read()
    doc = db.create_document(name=filename, source_type="file", size_bytes=len(contents))
    dest = os.path.join(settings.upload_dir, f"{doc['id']}_{filename}")
    with open(dest, "wb") as f:
        f.write(contents)
    background.add_task(_process_file, doc["id"], dest, filename)
    return doc


@router.post("/url")
async def ingest_url(req: UrlIngestRequest, background: BackgroundTasks):
    url = req.url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(400, "URL must start with http:// or https://")
    doc = db.create_document(name=url, source_type="url", size_bytes=0)
    background.add_task(_process_url, doc["id"], url)
    return doc


@router.delete("/{document_id}")
def delete_document(document_id: str):
    doc = db.get_document(document_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    try:
        vector_store.delete_document(document_id)
    except Exception:  # noqa: BLE001
        pass
    db.delete_document(document_id)
    return {"ok": True}
