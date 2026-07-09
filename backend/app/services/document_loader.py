"""Extract plain text from various document formats and web pages."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader
from docx import Document as DocxDocument

TEXT_EXTS = {".txt", ".md", ".markdown", ".rst"}
CODE_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".java", ".c", ".cpp", ".h",
    ".rs", ".rb", ".php", ".sh", ".yml", ".yaml", ".toml", ".ini", ".sql", ".html", ".css",
}


class UnsupportedFileError(Exception):
    pass


def extract_from_pdf(path: str) -> str:
    reader = PdfReader(path)
    parts = []
    for page in reader.pages:
        txt = page.extract_text() or ""
        if txt.strip():
            parts.append(txt)
    return "\n\n".join(parts)


def extract_from_docx(path: str) -> str:
    doc = DocxDocument(path)
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    # include tables
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def extract_from_csv(path: str) -> str:
    rows = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        for row in reader:
            rows.append(" | ".join(row))
    return "\n".join(rows)


def extract_from_json(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        data = json.load(f)
    return json.dumps(data, ensure_ascii=False, indent=2)


def extract_from_text(path: str) -> str:
    return Path(path).read_text(encoding="utf-8", errors="replace")


def extract_from_file(path: str, filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return extract_from_pdf(path)
    if ext == ".docx":
        return extract_from_docx(path)
    if ext == ".csv":
        return extract_from_csv(path)
    if ext == ".json":
        return extract_from_json(path)
    if ext in TEXT_EXTS or ext in CODE_EXTS:
        return extract_from_text(path)
    # Fallback: try to read as text
    try:
        return extract_from_text(path)
    except Exception as exc:  # noqa: BLE001
        raise UnsupportedFileError(f"Unsupported file type: {ext}") from exc


async def extract_from_url(url: str) -> tuple[str, str]:
    """Return (title, text) extracted from a web page."""
    async with httpx.AsyncClient(timeout=45, follow_redirects=True) as client:
        r = await client.get(url, headers={"User-Agent": "Mozilla/5.0 (RAG-bot)"})
        r.raise_for_status()
        html = r.text
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside"]):
        tag.decompose()
    title = (soup.title.string.strip() if soup.title and soup.title.string else url)
    text = soup.get_text(separator="\n")
    lines = [ln.strip() for ln in text.splitlines()]
    text = "\n".join(ln for ln in lines if ln)
    return title, text
