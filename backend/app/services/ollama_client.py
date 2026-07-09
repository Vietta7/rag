"""Async client for the Ollama HTTP API (embeddings + chat streaming)."""
from __future__ import annotations

import json
from typing import AsyncIterator

import httpx

from app.core.config import settings


class OllamaClient:
    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")

    async def list_models(self) -> list[dict]:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(f"{self.base_url}/api/tags")
            r.raise_for_status()
            data = r.json()
        return data.get("models", [])

    async def embed(self, text: str, model: str | None = None) -> list[float]:
        model = model or settings.embed_model
        async with httpx.AsyncClient(timeout=settings.request_timeout) as client:
            r = await client.post(
                f"{self.base_url}/api/embeddings",
                json={"model": model, "prompt": text},
            )
            r.raise_for_status()
            data = r.json()
        emb = data.get("embedding")
        if not emb:
            raise RuntimeError(f"Empty embedding returned for model {model}")
        return emb

    async def embed_batch(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        # Ollama embeddings endpoint is single-prompt; call sequentially.
        out: list[list[float]] = []
        for t in texts:
            out.append(await self.embed(t, model=model))
        return out

    async def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        tools: list[dict] | None = None,
        temperature: float = 0.4,
    ) -> dict:
        """Non-streaming chat. Returns the full assistant message dict."""
        model = model or settings.chat_model
        payload: dict = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if tools:
            payload["tools"] = tools
        async with httpx.AsyncClient(timeout=settings.request_timeout) as client:
            r = await client.post(f"{self.base_url}/api/chat", json=payload)
            r.raise_for_status()
            data = r.json()
        if data.get("error"):
            raise RuntimeError(data["error"])
        return data.get("message", {})

    async def chat_stream(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float = 0.4,
    ) -> AsyncIterator[str]:
        """Yield content tokens from a streaming chat completion."""
        model = model or settings.chat_model
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": temperature},
        }
        async with httpx.AsyncClient(timeout=settings.request_timeout) as client:
            async with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if chunk.get("error"):
                        raise RuntimeError(chunk["error"])
                    msg = chunk.get("message") or {}
                    token = msg.get("content")
                    if token:
                        yield token
                    if chunk.get("done"):
                        break


ollama = OllamaClient()
