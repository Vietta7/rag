"""Tool definitions (OpenAI/Ollama function-calling schema) and dispatcher."""
from __future__ import annotations

from typing import Any

from app.services import web_tools

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the internet for current or external information. "
                "Use this when the user asks about recent events, facts you are unsure of, "
                "documentation, or anything not in the provided document context. "
                "Returns a list of results with titles, URLs and snippets."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query, phrased for a search engine.",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_page",
            "description": (
                "Open a specific web page URL and read its full text content. "
                "Use this after web_search to read the most relevant result(s) in detail "
                "before answering."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "The full http(s) URL of the page to read.",
                    }
                },
                "required": ["url"],
            },
        },
    },
]


async def dispatch_tool(name: str, arguments: dict[str, Any]) -> tuple[str, dict]:
    """Execute a tool call. Returns (text_for_model, structured_payload_for_ui)."""
    if name == "web_search":
        query = (arguments or {}).get("query", "").strip()
        if not query:
            return "Error: empty query", {"results": []}
        results = await web_tools.web_search(query)
        text = web_tools.format_search_results(results)
        return text, {"query": query, "results": results}

    if name == "fetch_page":
        url = (arguments or {}).get("url", "").strip()
        if not url:
            return "Error: empty url", {}
        page = await web_tools.fetch_page(url)
        if page.get("error"):
            return f"Error fetching {url}: {page['error']}", page
        text = f"Title: {page['title']}\n\n{page['text']}"
        return text, {
            "url": page["url"],
            "title": page["title"],
            "chars": len(page["text"]),
        }

    return f"Unknown tool: {name}", {}
