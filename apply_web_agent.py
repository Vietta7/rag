#!/usr/bin/env python3
"""
apply_web_agent.py
------------------
Обновляет проект "Local ChatGPT + RAG" (первая версия) до версии
с доступом в интернет: агент + SearXNG + web_search/fetch_page + шаги в UI.

ЗАПУСК из КОРНЯ проекта (там, где лежит docker-compose.yml):

    python3 apply_web_agent.py

Что делает:
  * создаёт новые файлы (searxng/settings.yml, web_tools.py, tools.py, agent.py, AgentSteps.jsx)
  * аккуратно патчит существующие файлы (config.py, ollama_client.py, schemas.py,
    chat.py, docker-compose.yml, client.js, Message.jsx, App.jsx, styles.css)
  * делает резервную копию каждого изменяемого файла рядом (*.bak)
  * идемпотентен: повторный запуск ничего не ломает (пропускает уже применённое)
  * порт фронтенда: 3000 (как в исходной версии)

После выполнения:  docker compose up --build
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path.cwd()
GREEN, YELLOW, RED, RESET = "\033[92m", "\033[93m", "\033[91m", "\033[0m"


def ok(msg): print(f"{GREEN}[OK]{RESET} {msg}")
def skip(msg): print(f"{YELLOW}[SKIP]{RESET} {msg}")
def err(msg): print(f"{RED}[ERR]{RESET} {msg}")


def check_root() -> bool:
    if not (ROOT / "docker-compose.yml").exists() or not (ROOT / "backend").exists():
        err("Не найден docker-compose.yml или папка backend/.")
        err("Запусти скрипт из КОРНЯ проекта (рядом с docker-compose.yml).")
        return False
    return True


def write_new(rel: str, content: str):
    """Создать новый файл (перезаписывает, если уже есть — с бэкапом)."""
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy(path, path.with_suffix(path.suffix + ".bak"))
        skip(f"{rel} уже существует — перезаписан (бэкап .bak создан)")
    path.write_text(content, encoding="utf-8")
    ok(f"создан {rel}")


def patch(rel: str, old: str, new: str, marker: str, desc: str):
    """Заменить old->new в файле, если marker ещё не найден (идемпотентно)."""
    path = ROOT / rel
    if not path.exists():
        err(f"{rel} не найден — пропускаю ({desc})")
        return
    text = path.read_text(encoding="utf-8")
    if marker in text:
        skip(f"{rel}: {desc} — уже применено")
        return
    if old not in text:
        err(f"{rel}: не найден фрагмент для '{desc}'. Проверь вручную.")
        return
    shutil.copy(path, path.with_suffix(path.suffix + ".bak"))
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    ok(f"{rel}: {desc}")


def append(rel: str, addition: str, marker: str, desc: str):
    path = ROOT / rel
    if not path.exists():
        err(f"{rel} не найден — пропускаю ({desc})")
        return
    text = path.read_text(encoding="utf-8")
    if marker in text:
        skip(f"{rel}: {desc} — уже применено")
        return
    shutil.copy(path, path.with_suffix(path.suffix + ".bak"))
    path.write_text(text.rstrip() + "\n\n" + addition, encoding="utf-8")
    ok(f"{rel}: {desc}")


# ======================================================================
# NEW FILES
# ======================================================================

SEARXNG_SETTINGS = '''# SearXNG configuration for programmatic (JSON) access from the RAG agent.
use_default_settings: true

general:
  instance_name: "Local RAG Search"
  debug: false

server:
  secret_key: "change-me-to-a-long-random-string-0192837465"
  limiter: false
  image_proxy: false
  method: "GET"

search:
  # IMPORTANT: enable JSON so the backend can parse results.
  formats:
    - html
    - json
  safe_search: 0
  autocomplete: ""
  default_lang: "auto"

engines:
  - name: google
    disabled: false
  - name: bing
    disabled: false
  - name: duckduckgo
    disabled: false
  - name: yandex
    disabled: false
  - name: brave
    disabled: false
  - name: wikipedia
    disabled: false

outgoing:
  request_timeout: 10.0
  max_request_timeout: 15.0
  pool_connections: 100
  pool_maxsize: 20
'''

WEB_TOOLS = '''"""Web tools available to the agent: search (SearXNG) and page fetching."""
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
        lines.append(f"{i}. {r['title']}\\n   URL: {r['url']}\\n   {r['snippet']}")
    return "\\n\\n".join(lines)
'''

TOOLS = '''"""Tool definitions (OpenAI/Ollama function-calling schema) and dispatcher."""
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
        text = f"Title: {page['title']}\\n\\n{page['text']}"
        return text, {
            "url": page["url"],
            "title": page["title"],
            "chars": len(page["text"]),
        }

    return f"Unknown tool: {name}", {}
'''

AGENT = '''"""Agent loop: model reasons, calls web tools, then produces a final answer."""
from __future__ import annotations

import json
from typing import AsyncIterator

from app.core.config import settings
from app.services import tools as tool_registry
from app.services.ollama_client import ollama

AGENT_SYSTEM_PROMPT = (
    "You are a helpful AI assistant with access to the internet through tools.\\n"
    "You can call `web_search` to find information and `fetch_page` to read a page in full.\\n\\n"
    "Guidelines:\\n"
    "- If the user's question needs current, external, or factual information you are not "
    "certain about, use web_search first, then fetch_page on the most relevant results.\\n"
    "- If document context is provided, prefer it; use the web to fill gaps or verify.\\n"
    "- Do not over-search: a couple of focused searches are usually enough.\\n"
    "- Always cite the web sources you used as a Markdown list of links at the end.\\n"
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
                "content": f"Context from the user's documents:\\n\\n{doc_context}",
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
'''

AGENT_STEPS_JSX = '''import React, { useState } from "react";

const LABELS = {
  web_search: "\u041f\u043e\u0438\u0441\u043a \u0432 \u0438\u043d\u0442\u0435\u0440\u043d\u0435\u0442\u0435",
  fetch_page: "\u0427\u0442\u0435\u043d\u0438\u0435 \u0441\u0442\u0440\u0430\u043d\u0438\u0446\u044b",
};

function StepIcon({ name }) {
  if (name === "web_search") return <span className="step-icon">🔍</span>;
  if (name === "fetch_page") return <span className="step-icon">📄</span>;
  return <span className="step-icon">⚙️</span>;
}

export default function AgentSteps({ steps, running }) {
  const [open, setOpen] = useState(true);
  if (!steps || steps.length === 0) return null;

  return (
    <div className="agent-steps">
      <button className="steps-toggle" onClick={() => setOpen((o) => !o)}>
        {open ? "\u25be" : "\u25b8"} {running ? "\u0410\u0433\u0435\u043d\u0442 \u0440\u0430\u0431\u043e\u0442\u0430\u0435\u0442\u2026" : "\u0428\u0430\u0433\u0438 \u0430\u0433\u0435\u043d\u0442\u0430"} ({steps.length})
      </button>
      {open && (
        <div className="steps-list">
          {steps.map((s, i) => (
            <div key={i} className="step-item">
              <div className="step-head">
                <StepIcon name={s.name} />
                <span className="step-label">{LABELS[s.name] || s.name}</span>
                {s.status === "running" && <span className="step-spinner">\u23f3</span>}
                {s.status === "done" && <span className="step-check">\u2713</span>}
              </div>

              {s.name === "web_search" && s.query && (
                <div className="step-detail">
                  \u0437\u0430\u043f\u0440\u043e\u0441: <em>{s.query}</em>
                </div>
              )}
              {s.name === "web_search" && s.results?.length > 0 && (
                <div className="step-results">
                  {s.results.map((r, j) => (
                    <a
                      key={j}
                      href={r.url}
                      target="_blank"
                      rel="noreferrer"
                      className="step-result-link"
                      title={r.snippet}
                    >
                      {r.title || r.url}
                    </a>
                  ))}
                </div>
              )}
              {s.name === "fetch_page" && s.url && (
                <div className="step-detail">
                  <a href={s.url} target="_blank" rel="noreferrer">
                    {s.title || s.url}
                  </a>
                  {s.chars ? ` \u00b7 ${s.chars} \u0441\u0438\u043c\u0432\u043e\u043b\u043e\u0432` : ""}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
'''

CHAT_PY = '''"""Chat endpoint with SSE streaming, RAG, and optional web-agent mode."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.core.config import settings
from app.core.db import db
from app.models.schemas import ChatRequest
from app.services import agent, rag
from app.services.ollama_client import ollama

router = APIRouter(prefix="/api", tags=["chat"])


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\\ndata: {json.dumps(data, ensure_ascii=False)}\\n\\n"


@router.post("/chat")
async def chat(req: ChatRequest):
    message = req.message.strip()
    if not message:
        raise HTTPException(400, "Empty message")

    model = req.model or settings.chat_model

    conv = db.get_conversation(req.conversation_id) if req.conversation_id else None
    if conv is None:
        title = message[:60] + ("\u2026" if len(message) > 60 else "")
        conv = db.create_conversation(title=title, model=model)
    conversation_id = conv["id"]

    history = db.get_messages(conversation_id)
    db.add_message(conversation_id, "user", message)

    doc_sources: list[dict] = []
    context = ""
    if req.use_rag:
        try:
            hits = await rag.retrieve(message)
            context, doc_sources = rag.build_context_block(hits)
        except Exception:  # noqa: BLE001
            context, doc_sources = "", []

    # ---------------- Agent (web) mode ----------------
    if req.use_web:
        base_messages = [
            {"role": m["role"], "content": m["content"]}
            for m in history
            if m["role"] in ("user", "assistant")
        ]
        base_messages.append({"role": "user", "content": message})

        async def agent_stream():
            yield _sse("meta", {"conversation_id": conversation_id, "sources": doc_sources, "model": model})
            collected: list[str] = []
            web_sources: list[dict] = []
            try:
                async for ev in agent.run_agent(base_messages, model=model, doc_context=context):
                    etype = ev.get("type")
                    if etype == "tool_call":
                        yield _sse("tool_call", {"name": ev["name"], "arguments": ev["arguments"]})
                    elif etype == "tool_result":
                        yield _sse("tool_result", {"name": ev["name"], "payload": ev["payload"]})
                    elif etype == "sources":
                        web_sources = ev["sources"]
                        yield _sse("web_sources", {"sources": web_sources})
                    elif etype == "token":
                        collected.append(ev["content"])
                        yield _sse("token", {"content": ev["content"]})
                    elif etype == "error":
                        yield _sse("error", {"message": ev["message"]})
            except Exception as exc:  # noqa: BLE001
                yield _sse("error", {"message": str(exc)})

            answer = "".join(collected).strip()
            if answer:
                all_sources = doc_sources + [
                    {"index": i + 1, "document_name": s.get("title") or s.get("url"),
                     "url": s.get("url"), "snippet": "", "score": None}
                    for i, s in enumerate(web_sources)
                ]
                db.add_message(conversation_id, "assistant", answer, sources=all_sources)
                db.touch_conversation(conversation_id, model=model)
            yield _sse("done", {"conversation_id": conversation_id})

        return StreamingResponse(
            agent_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---------------- Simple RAG / plain chat mode ----------------
    messages = rag.build_messages(history, message, context)

    async def event_stream():
        yield _sse("meta", {"conversation_id": conversation_id, "sources": doc_sources, "model": model})
        collected: list[str] = []
        try:
            async for token in ollama.chat_stream(messages, model=model):
                collected.append(token)
                yield _sse("token", {"content": token})
        except Exception as exc:  # noqa: BLE001
            yield _sse("error", {"message": str(exc)})
        answer = "".join(collected).strip()
        if answer:
            db.add_message(conversation_id, "assistant", answer, sources=doc_sources)
            db.touch_conversation(conversation_id, model=model)
        yield _sse("done", {"conversation_id": conversation_id})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
'''

STYLES_ADD = '''/* ---------- Agent steps ---------- */
.agent-steps {
  margin-bottom: 14px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-elev);
  overflow: hidden;
}
.steps-toggle {
  width: 100%;
  text-align: left;
  background: none;
  border: none;
  color: var(--accent);
  cursor: pointer;
  font-size: 13px;
  padding: 10px 12px;
  font-weight: 600;
}
.steps-list {
  padding: 0 12px 10px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.step-item {
  border-left: 2px solid var(--border);
  padding-left: 10px;
}
.step-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.step-icon { font-size: 14px; }
.step-label { font-weight: 600; }
.step-spinner { animation: pulse 1.2s infinite; }
@keyframes pulse { 50% { opacity: 0.3; } }
.step-check { color: var(--green); }
.step-detail {
  font-size: 12.5px;
  color: var(--text-dim);
  margin-top: 4px;
}
.step-detail em { color: var(--text); font-style: normal; }
.step-detail a { color: var(--accent); }
.step-results {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-top: 5px;
}
.step-result-link {
  font-size: 12.5px;
  color: var(--accent);
  text-decoration: none;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.step-result-link:hover { text-decoration: underline; }
'''


def main():
    print(f"\n=== Обновление до версии с доступом в интернет ===")
    print(f"Каталог проекта: {ROOT}\n")
    if not check_root():
        sys.exit(1)

    # ---- 1. NEW FILES ----
    write_new("searxng/settings.yml", SEARXNG_SETTINGS)
    write_new("backend/app/services/web_tools.py", WEB_TOOLS)
    write_new("backend/app/services/tools.py", TOOLS)
    write_new("backend/app/services/agent.py", AGENT)
    write_new("frontend/src/components/AgentSteps.jsx", AGENT_STEPS_JSX)

    # ---- 2. chat.py: заменить целиком ----
    write_new("backend/app/api/chat.py", CHAT_PY)

    # ---- 3. config.py ----
    patch(
        "backend/app/core/config.py",
        old='    qdrant_collection: str = "documents"\n',
        new=(
            '    qdrant_collection: str = "documents"\n\n'
            '    # --- Web search (SearXNG) ---\n'
            '    searxng_url: str = "http://searxng:8080"\n'
            '    web_search_results: int = 5\n'
            '    fetch_page_max_chars: int = 6000\n\n'
            '    # --- Agent ---\n'
            '    agent_max_steps: int = 6\n'
        ),
        marker="searxng_url",
        desc="+ настройки SearXNG и агента",
    )

    # ---- 4. ollama_client.py: добавить метод chat() перед chat_stream() ----
    patch(
        "backend/app/services/ollama_client.py",
        old="    async def chat_stream(",
        new=(
            '    async def chat(\n'
            '        self,\n'
            '        messages: list[dict],\n'
            '        model: str | None = None,\n'
            '        tools: list[dict] | None = None,\n'
            '        temperature: float = 0.4,\n'
            '    ) -> dict:\n'
            '        """Non-streaming chat. Returns the full assistant message dict."""\n'
            '        model = model or settings.chat_model\n'
            '        payload: dict = {\n'
            '            "model": model,\n'
            '            "messages": messages,\n'
            '            "stream": False,\n'
            '            "options": {"temperature": temperature},\n'
            '        }\n'
            '        if tools:\n'
            '            payload["tools"] = tools\n'
            '        async with httpx.AsyncClient(timeout=settings.request_timeout) as client:\n'
            '            r = await client.post(f"{self.base_url}/api/chat", json=payload)\n'
            '            r.raise_for_status()\n'
            '            data = r.json()\n'
            '        if data.get("error"):\n'
            '            raise RuntimeError(data["error"])\n'
            '        return data.get("message", {})\n\n'
            '    async def chat_stream('
        ),
        marker="Non-streaming chat. Returns",
        desc="+ метод chat() для tool calling",
    )

    # ---- 5. schemas.py: use_web ----
    patch(
        "backend/app/models/schemas.py",
        old="    use_rag: bool = True\n",
        new="    use_rag: bool = True\n    use_web: bool = False\n",
        marker="use_web",
        desc="+ поле use_web в ChatRequest",
    )

    # ---- 6. docker-compose.yml: сервис searxng + SEARXNG_URL + depends_on ----
    patch(
        "docker-compose.yml",
        old="  backend:\n    build: ./backend\n",
        new=(
            "  searxng:\n"
            "    image: searxng/searxng:latest\n"
            "    restart: unless-stopped\n"
            "    volumes:\n"
            "      - ./searxng:/etc/searxng:rw\n"
            "    environment:\n"
            '      SEARXNG_BASE_URL: "http://localhost:8080/"\n'
            "    ports:\n"
            '      - "8080:8080"\n\n'
            "  backend:\n    build: ./backend\n"
        ),
        marker="searxng/searxng:latest",
        desc="+ сервис searxng",
    )
    patch(
        "docker-compose.yml",
        old='      QDRANT_COLLECTION: "documents"\n',
        new='      QDRANT_COLLECTION: "documents"\n      SEARXNG_URL: "http://searxng:8080"\n',
        marker="SEARXNG_URL",
        desc="+ SEARXNG_URL в backend.environment",
    )
    patch(
        "docker-compose.yml",
        old="    depends_on:\n      qdrant:\n        condition: service_started\n",
        new=(
            "    depends_on:\n"
            "      qdrant:\n        condition: service_started\n"
            "      searxng:\n        condition: service_started\n"
        ),
        marker="searxng:\n        condition: service_started",
        desc="+ зависимость backend от searxng",
    )

    # ---- 7. client.js ----
    patch(
        "frontend/src/api/client.js",
        old="  { conversationId, message, model, useRag },\n  { onMeta, onToken, onError, onDone, signal }",
        new=(
            "  { conversationId, message, model, useRag, useWeb },\n"
            "  { onMeta, onToken, onError, onDone, onToolCall, onToolResult, onWebSources, signal }"
        ),
        marker="onToolCall, onToolResult, onWebSources",
        desc="+ новые колбэки в streamChat",
    )
    patch(
        "frontend/src/api/client.js",
        old="      use_rag: useRag,\n    }),",
        new="      use_rag: useRag,\n      use_web: useWeb,\n    }),",
        marker="use_web: useWeb",
        desc="+ use_web в теле запроса",
    )
    patch(
        "frontend/src/api/client.js",
        old=(
            '      if (event === "meta") onMeta?.(parsed);\n'
            '      else if (event === "token") onToken?.(parsed.content);\n'
            '      else if (event === "error") onError?.(new Error(parsed.message));\n'
            '      else if (event === "done") onDone?.(parsed);'
        ),
        new=(
            '      if (event === "meta") onMeta?.(parsed);\n'
            '      else if (event === "token") onToken?.(parsed.content);\n'
            '      else if (event === "tool_call") onToolCall?.(parsed);\n'
            '      else if (event === "tool_result") onToolResult?.(parsed);\n'
            '      else if (event === "web_sources") onWebSources?.(parsed.sources);\n'
            '      else if (event === "error") onError?.(new Error(parsed.message));\n'
            '      else if (event === "done") onDone?.(parsed);'
        ),
        marker='event === "tool_call"',
        desc="+ обработка событий агента (SSE)",
    )

    # ---- 8. Message.jsx ----
    patch(
        "frontend/src/components/Message.jsx",
        old='import Sources from "./Sources.jsx";\n',
        new='import Sources from "./Sources.jsx";\nimport AgentSteps from "./AgentSteps.jsx";\n',
        marker="AgentSteps",
        desc="+ импорт AgentSteps",
    )
    patch(
        "frontend/src/components/Message.jsx",
        old="export default function Message({ role, content, sources, streaming }) {",
        new="export default function Message({ role, content, sources, steps, streaming }) {",
        marker="sources, steps, streaming",
        desc="+ проп steps",
    )
    patch(
        "frontend/src/components/Message.jsx",
        old='      <div className="msg-body">\n',
        new=(
            '      <div className="msg-body">\n'
            "        {!isUser && steps?.length > 0 && (\n"
            "          <AgentSteps steps={steps} running={streaming && !content} />\n"
            "        )}\n"
        ),
        marker="<AgentSteps steps={steps}",
        desc="+ рендер шагов агента",
    )

    # ---- 9. App.jsx ----
    patch(
        "frontend/src/App.jsx",
        old="  const [useRag, setUseRag] = useState(true);\n",
        new="  const [useRag, setUseRag] = useState(true);\n  const [useWeb, setUseWeb] = useState(false);\n",
        marker="const [useWeb, setUseWeb]",
        desc="+ состояние useWeb",
    )
    patch(
        "frontend/src/App.jsx",
        old='const assistantMsg = { id: "tmp-a", role: "assistant", content: "", sources: [] };',
        new='const assistantMsg = { id: "tmp-a", role: "assistant", content: "", sources: [], steps: [] };',
        marker='sources: [], steps: []',
        desc="+ steps в assistantMsg",
    )
    # Заменяем весь блок streamChat(...) целиком
    OLD_STREAM = '''    await streamChat(
      { conversationId: activeId, message: text, model, useRag },
      {
        signal: controller.signal,
        onMeta: (meta) => {
          convId = meta.conversation_id;
          setMessages((m) => {
            const copy = [...m];
            copy[copy.length - 1] = { ...copy[copy.length - 1], sources: meta.sources || [] };
            return copy;
          });
        },
        onToken: (tok) => {
          setMessages((m) => {
            const copy = [...m];
            const last = copy[copy.length - 1];
            copy[copy.length - 1] = { ...last, content: last.content + tok };
            return copy;
          });
        },
        onError: (err) => {
          setMessages((m) => {
            const copy = [...m];
            const last = copy[copy.length - 1];
            copy[copy.length - 1] = {
              ...last,
              content: last.content + `\\n\\n\u26a0\ufe0f \u041e\u0448\u0438\u0431\u043a\u0430: ${err.message}`,
            };
            return copy;
          });
        },
        onDone: async () => {
          setStreaming(false);
          abortRef.current = null;
          if (!activeId && convId) setActiveId(convId);
          await refreshConversations();
        },
      }
    );'''
    NEW_STREAM = '''    const updateLast = (patch) =>
      setMessages((m) => {
        const copy = [...m];
        const last = copy[copy.length - 1];
        copy[copy.length - 1] = typeof patch === "function" ? patch(last) : { ...last, ...patch };
        return copy;
      });

    await streamChat(
      { conversationId: activeId, message: text, model, useRag, useWeb },
      {
        signal: controller.signal,
        onMeta: (meta) => {
          convId = meta.conversation_id;
          updateLast((last) => ({ ...last, sources: meta.sources || [] }));
        },
        onToolCall: (tc) => {
          updateLast((last) => ({
            ...last,
            steps: [
              ...(last.steps || []),
              { name: tc.name, query: tc.arguments?.query, url: tc.arguments?.url, status: "running" },
            ],
          }));
        },
        onToolResult: (tr) => {
          updateLast((last) => {
            const steps = [...(last.steps || [])];
            for (let i = steps.length - 1; i >= 0; i--) {
              if (steps[i].name === tr.name && steps[i].status === "running") {
                steps[i] = {
                  ...steps[i],
                  status: "done",
                  results: tr.payload?.results,
                  title: tr.payload?.title,
                  url: tr.payload?.url || steps[i].url,
                  chars: tr.payload?.chars,
                };
                break;
              }
            }
            return { ...last, steps };
          });
        },
        onWebSources: (srcs) => {
          updateLast((last) => ({
            ...last,
            sources: [
              ...(last.sources || []),
              ...srcs.map((s, i) => ({
                index: (last.sources?.length || 0) + i + 1,
                document_name: s.title || s.url,
                url: s.url,
                snippet: "",
                score: null,
              })),
            ],
          }));
        },
        onToken: (tok) => {
          updateLast((last) => ({ ...last, content: last.content + tok }));
        },
        onError: (err) => {
          updateLast((last) => ({
            ...last,
            content: last.content + `\\n\\n\u26a0\ufe0f \u041e\u0448\u0438\u0431\u043a\u0430: ${err.message}`,
          }));
        },
        onDone: async () => {
          setStreaming(false);
          abortRef.current = null;
          if (!activeId && convId) setActiveId(convId);
          await refreshConversations();
        },
      }
    );'''
    patch(
        "frontend/src/App.jsx",
        old=OLD_STREAM,
        new=NEW_STREAM,
        marker="onToolCall: (tc) =>",
        desc="~ обработчики streamChat (шаги агента)",
    )
    # Добавить тумблер Интернет
    patch(
        "frontend/src/App.jsx",
        old="              \u041f\u043e\u0438\u0441\u043a \u043f\u043e \u0434\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u0430\u043c\n            </label>\n            <select value={model}",
        new=(
            "              \u041f\u043e\u0438\u0441\u043a \u043f\u043e \u0434\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u0430\u043c\n            </label>\n"
            '            <label className="rag-toggle">\n'
            "              <input\n"
            '                type="checkbox"\n'
            "                checked={useWeb}\n"
            "                onChange={(e) => setUseWeb(e.target.checked)}\n"
            "              />\n"
            "              🌐 \u0418\u043d\u0442\u0435\u0440\u043d\u0435\u0442\n            </label>\n"
            "            <select value={model}"
        ),
        marker="🌐 \u0418\u043d\u0442\u0435\u0440\u043d\u0435\u0442",
        desc="+ тумблер Интернет",
    )
    # Передать steps в Message
    patch(
        "frontend/src/App.jsx",
        old="              sources={m.sources}\n              streaming={streaming",
        new="              sources={m.sources}\n              steps={m.steps}\n              streaming={streaming",
        marker="steps={m.steps}",
        desc="+ проп steps в <Message>",
    )

    # ---- 10. styles.css ----
    append(
        "frontend/src/styles.css",
        STYLES_ADD,
        marker=".agent-steps {",
        desc="+ стили шагов агента",
    )

    print(f"\n{GREEN}=== Готово ==={RESET}")
    print("Резервные копии изменённых файлов сохранены рядом с расширением .bak")
    print("Теперь запусти:\n")
    print("    docker compose up --build\n")
    print("Фронтенд: http://localhost:3000   |   SearXNG: http://localhost:8080")


if __name__ == "__main__":
    main()
