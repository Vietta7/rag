"""Web tools available to the agent: search (SearXNG) and page fetching."""
from __future__ import annotations

import httpx

from app.core.config import settings
from app.services.document_loader import extract_from_url


async def web_search(query: str, num_results: int | None = None) -> list[dict]:
    """Query the local SearXNG instance and return a list of results."""
    num_results = num_results or settings.web_search_results
    params = {
        "q": query,
        "format": "json",
        "language": "auto",
        "safesearch": 0,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(f"{settings.searxng_url}/search", params=params)
        r.raise_for_status()
        data = r.json()

    results = []
    for item in data.get("results", [])[:num_results]:
        results.append(
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": (item.get("content") or "").strip(),
                "engine": item.get("engine", ""),
            }
        )
    return results


async def fetch_page(url: str) -> dict:
    """Fetch a web page and return cleaned text (capped)."""
    try:
        title, text = await extract_from_url(url)
    except Exception as exc:  # noqa: BLE001
        return {"url": url, "title": "", "text": "", "error": str(exc)}
    text = text[: settings.fetch_page_max_chars]
    return {"url": url, "title": title, "text": text, "error": None}


def format_search_results(results: list[dict]) -> str:
    if not results:
        return "No results found."
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r['title']}\n   URL: {r['url']}\n   {r['snippet']}")
    return "\n\n".join(lines)
