"""Split text into overlapping chunks, respecting paragraph boundaries."""
from __future__ import annotations

import re

from app.core.config import settings


def _split_paragraphs(text: str) -> list[str]:
    # Split on blank lines; keep non-empty paragraphs.
    paras = re.split(r"\n\s*\n", text)
    return [p.strip() for p in paras if p.strip()]


def chunk_text(
    text: str,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[str]:
    chunk_size = chunk_size or settings.chunk_size
    overlap = overlap or settings.chunk_overlap

    text = text.strip()
    if not text:
        return []

    paragraphs = _split_paragraphs(text)
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        # If a single paragraph is larger than chunk_size, hard-split it.
        if len(para) > chunk_size:
            if current:
                chunks.append(current)
                current = ""
            for i in range(0, len(para), chunk_size - overlap):
                chunks.append(para[i : i + chunk_size])
            continue

        if len(current) + len(para) + 1 <= chunk_size:
            current = f"{current}\n{para}" if current else para
        else:
            if current:
                chunks.append(current)
            # start new chunk with overlap tail of previous chunk
            tail = current[-overlap:] if overlap and current else ""
            current = f"{tail}\n{para}".strip() if tail else para

    if current:
        chunks.append(current)

    # Final cleanup: drop empties, dedup consecutive identical
    result = []
    for c in chunks:
        c = c.strip()
        if c and (not result or result[-1] != c):
            result.append(c)
    return result
