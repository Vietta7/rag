"""Application configuration loaded from environment variables."""
from __future__ import annotations

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Ollama ---
    ollama_base_url: str = "http://host.docker.internal:11434"
    chat_model: str = "qwen2.5-coder-14b-q4km:latest"
    embed_model: str = "nomic-embed-text:latest"
    embed_dim: int = 768  # nomic-embed-text output dimension

    # --- Qdrant ---
    qdrant_url: str = "http://qdrant:6333"
    qdrant_collection: str = "documents"

    # --- Web search (SearXNG) ---
    searxng_url: str = "http://searxng:8080"
    web_search_results: int = 5
    fetch_page_max_chars: int = 6000

    # --- Agent ---
    agent_max_steps: int = 6

    # --- Storage ---
    data_dir: str = "/data"
    sqlite_path: str = "/data/app.db"
    upload_dir: str = "/data/uploads"

    # --- RAG params ---
    chunk_size: int = 900          # characters per chunk
    chunk_overlap: int = 150       # overlap between chunks
    top_k: int = 5                 # retrieved chunks per query
    score_threshold: float = 0.25  # minimum cosine similarity

    # --- Generation ---
    request_timeout: int = 600
    max_context_chars: int = 8000  # cap on injected context

    # --- Server ---
    cors_origins: str = "*"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
