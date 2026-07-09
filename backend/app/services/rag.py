"""RAG orchestration: ingestion pipeline and retrieval / prompt building."""
from __future__ import annotations

from app.core.config import settings
from app.services.chunker import chunk_text
from app.services.document_loader import extract_from_file, extract_from_url
from app.services.ollama_client import ollama

SYSTEM_PROMPT = (
    "You are a helpful, precise AI assistant. Answer clearly and concisely.\n"
    "When context from the user's documents is provided, ground your answer strictly in it "
    "and cite the relevant sources inline using [n] markers that match the numbered sources.\n\n"
    "CRITICAL LANGUAGE RULE: You MUST respond in the same language the user used in their "
    "question, regardless of what language the source documents are written in. "
    "If the user writes in Russian, translate any relevant information from English documents "
    "and answer entirely in Russian. Never switch to English mid-answer.\n\n"
    "CRITICAL ACCURACY RULE: If the provided context does not contain enough relevant "
    "information to answer confidently, explicitly say so in the user's language "
    "(e.g. 'В предоставленных документах нет достаточной информации для ответа на этот "
    "вопрос.') instead of guessing or inventing facts. Do not pad an uncertain answer with "
    "plausible-sounding but unverified details."
)

async def ingest_file(document_id: str, path: str, filename: str) -> int:
    text = extract_from_file(path, filename)
    return await _index_text(document_id, filename, text)


async def ingest_url(document_id: str, url: str) -> tuple[str, int]:
    title, text = await extract_from_url(url)
    n = await _index_text(document_id, title or url, text)
    return title or url, n


async def _index_text(document_id: str, name: str, text: str) -> int:
    from app.services.vector_store import vector_store

    chunks = chunk_text(text)
    if not chunks:
        raise ValueError("No extractable text found in document")
    embeddings = await ollama.embed_batch(chunks)
    count = vector_store.upsert_chunks(document_id, name, chunks, embeddings)
    return count


async def retrieve(query: str) -> list[dict]:
    from app.services.vector_store import vector_store

    if vector_store.count() == 0:
        return []
    query_vec = await ollama.embed(query)
    hits = vector_store.search(
        query_vec, top_k=settings.top_k, score_threshold=settings.score_threshold
    )
    # If even the best hit is weak, treat as "no relevant context" rather than
    # feeding the model noisy chunks that lead to hallucinated answers.
    if hits and hits[0]["score"] < settings.score_threshold:
        return []
    return hits


def build_context_block(hits: list[dict]) -> tuple[str, list[dict]]:
    """Return (context_text, sources) capped at max_context_chars."""
    if not hits:
        return "", []
    parts: list[str] = []
    sources: list[dict] = []
    total = 0
    for i, hit in enumerate(hits, start=1):
        snippet = hit["text"].strip()
        block = f"[{i}] Source: {hit['document_name']}\n{snippet}"
        if total + len(block) > settings.max_context_chars:
            break
        parts.append(block)
        total += len(block)
        sources.append(
            {
                "index": i,
                "document_id": hit["document_id"],
                "document_name": hit["document_name"],
                "chunk_index": hit["chunk_index"],
                "score": round(float(hit["score"]), 4),
                "snippet": snippet[:300],
            }
        )
    return "\n\n".join(parts), sources


def build_messages(
    history: list[dict], user_query: str, context: str
) -> list[dict]:
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for m in history:
        if m["role"] in ("user", "assistant"):
            messages.append({"role": m["role"], "content": m["content"]})

    if context:
        user_content = (
            f"Context from my documents:\n\n{context}\n\n"
            f"---\nUsing the context above where relevant, answer this question:\n{user_query}\n\n"
            f"(Напоминание: ответь на том же языке, на котором задан вопрос выше. "
            f"Если в контексте нет ответа — честно скажи об этом.)"
        )
    else:
        user_content = user_query
    messages.append({"role": "user", "content": user_content})
    return messages