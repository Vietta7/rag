"""Agent loop: model reasons, calls web tools, then produces a final answer."""
from __future__ import annotations

import json
from typing import AsyncIterator

from app.core.config import settings
from app.services import tools as tool_registry
from app.services.ollama_client import ollama

AGENT_SYSTEM_PROMPT = (
    "You are a helpful AI assistant with access to the internet through tools.\n"
    "You can call `web_search` to find information and `fetch_page` to read a page in full.\n\n"
    "Guidelines:\n"
    "- If the user's question needs current, external, or factual information you are not "
    "certain about, use web_search first, then fetch_page on the most relevant results.\n"
    "- If document context is provided, prefer it; use the web to fill gaps or verify.\n"
    "- Do not over-search: a couple of focused searches are usually enough.\n"
    "- Always cite the web sources you used as a Markdown list of links at the end.\n"
    "- Answer in the user's language. Be accurate; never invent URLs or facts."
)


def _extract_tool_calls(message: dict) -> list[dict]:
    """Normalise Ollama tool_calls into [{name, arguments}]."""
    calls = message.get("tool_calls") or []
    out = []
    for c in calls:
        fn = c.get("function", {})
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {}
        out.append({"name": fn.get("name", ""), "arguments": args or {}})
    return out


async def run_agent(
    base_messages: list[dict],
    model: str,
    doc_context: str = "",
) -> AsyncIterator[dict]:
    """Drive the tool-calling loop, then stream the final answer."""
    messages: list[dict] = [{"role": "system", "content": AGENT_SYSTEM_PROMPT}]
    messages.extend(base_messages)

    if doc_context:
        messages.append(
            {
                "role": "system",
                "content": f"Context from the user's documents:\n\n{doc_context}",
            }
        )

    web_sources: list[dict] = []

    for _ in range(settings.agent_max_steps):
        try:
            msg = await ollama.chat(messages, model=model, tools=tool_registry.TOOL_DEFINITIONS)
        except Exception as exc:  # noqa: BLE001
            yield {"type": "error", "message": f"Model error: {exc}"}
            return

        tool_calls = _extract_tool_calls(msg)
        if not tool_calls:
            break

        messages.append(
            {
                "role": "assistant",
                "content": msg.get("content", "") or "",
                "tool_calls": msg.get("tool_calls", []),
            }
        )

        for call in tool_calls:
            name, args = call["name"], call["arguments"]
            yield {"type": "tool_call", "name": name, "arguments": args}
            try:
                text, payload = await tool_registry.dispatch_tool(name, args)
            except Exception as exc:  # noqa: BLE001
                text, payload = f"Tool error: {exc}", {}
            yield {"type": "tool_result", "name": name, "payload": payload}

            if name == "web_search":
                for r in payload.get("results", []):
                    web_sources.append({"title": r.get("title"), "url": r.get("url")})
            elif name == "fetch_page" and payload.get("url"):
                web_sources.append({"title": payload.get("title"), "url": payload["url"]})

            messages.append({"role": "tool", "content": text, "name": name})

    seen = set()
    deduped = []
    for s in web_sources:
        u = s.get("url")
        if u and u not in seen:
            seen.add(u)
            deduped.append(s)
    if deduped:
        yield {"type": "sources", "sources": deduped}

    messages.append(
        {
            "role": "system",
            "content": "Now write the final answer for the user based on everything above.",
        }
    )
    try:
        async for token in ollama.chat_stream(messages, model=model):
            yield {"type": "token", "content": token}
    except Exception as exc:  # noqa: BLE001
        yield {"type": "error", "message": f"Model error: {exc}"}
