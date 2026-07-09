"""Qdrant-backed vector store for document chunks."""
from __future__ import annotations

import uuid
from typing import Any

from qdrant_client import QdrantClient, models

from app.core.config import settings


class VectorStore:
    def __init__(self) -> None:
        self.client = QdrantClient(url=settings.qdrant_url, timeout=60)
        self.collection = settings.qdrant_collection
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        existing = {c.name for c in self.client.get_collections().collections}
        if self.collection not in existing:
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=models.VectorParams(
                    size=settings.embed_dim,
                    distance=models.Distance.COSINE,
                ),
            )
            # Index document_id for fast filtered deletes.
            self.client.create_payload_index(
                collection_name=self.collection,
                field_name="document_id",
                field_schema=models.PayloadSchemaType.KEYWORD,
            )

    def upsert_chunks(
        self,
        document_id: str,
        document_name: str,
        chunks: list[str],
        embeddings: list[list[float]],
    ) -> int:
        points = []
        for idx, (text, vec) in enumerate(zip(chunks, embeddings)):
            points.append(
                models.PointStruct(
                    id=str(uuid.uuid4()),
                    vector=vec,
                    payload={
                        "document_id": document_id,
                        "document_name": document_name,
                        "chunk_index": idx,
                        "text": text,
                    },
                )
            )
        if points:
            self.client.upsert(collection_name=self.collection, points=points, wait=True)
        return len(points)

    def search(
        self, query_vector: list[float], top_k: int, score_threshold: float
    ) -> list[dict[str, Any]]:
        results = self.client.query_points(
            collection_name=self.collection,
            query=query_vector,
            limit=top_k,
            score_threshold=score_threshold,
            with_payload=True,
        ).points
        out = []
        for r in results:
            payload = r.payload or {}
            out.append(
                {
                    "score": r.score,
                    "text": payload.get("text", ""),
                    "document_id": payload.get("document_id"),
                    "document_name": payload.get("document_name"),
                    "chunk_index": payload.get("chunk_index"),
                }
            )
        return out

    def delete_document(self, document_id: str) -> None:
        self.client.delete(
            collection_name=self.collection,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="document_id",
                            match=models.MatchValue(value=document_id),
                        )
                    ]
                )
            ),
            wait=True,
        )

    def count(self) -> int:
        return self.client.count(collection_name=self.collection).count


vector_store = VectorStore()
