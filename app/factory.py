"""Monta as peças reais (embeddings + banco vetorial + Gemini) a partir das configurações."""

from __future__ import annotations

from app.config import Settings
from app.llm.base import Embedder
from app.llm.gemini import GeminiEmbedder, GeminiGenerator
from app.rag import RagPipeline
from app.retriever import HybridRetriever
from app.store import VectorStore
from app.store_sqlite import SQLiteStore


def require_key(settings: Settings) -> str:
    if not settings.gemini_api_key:
        raise RuntimeError("Defina GEMINI_API_KEY no arquivo .env (veja .env.example).")
    return settings.gemini_api_key


def build_embedder(settings: Settings) -> Embedder:
    """Escolhe quem gera os embeddings. A dimensão do banco vem do embedder escolhido."""
    if settings.embed_provider == "local":
        from app.llm.local import LocalEmbedder

        return LocalEmbedder(settings.local_embed_model)
    if settings.embed_provider == "gemini":
        return GeminiEmbedder(
            require_key(settings), settings.gemini_embed_model, settings.gemini_embed_dim
        )
    raise ValueError(f"EMBED_PROVIDER inválido: {settings.embed_provider!r} (local ou gemini)")


def build_store(settings: Settings, dim: int) -> VectorStore | SQLiteStore:
    """Escolhe o banco vetorial. Os dois têm a mesma interface."""
    if settings.vector_backend == "pgvector":
        return VectorStore(settings.database_url, dim)
    if settings.vector_backend == "sqlite":
        return SQLiteStore(settings.sqlite_path, dim)
    raise ValueError(f"VECTOR_BACKEND inválido: {settings.vector_backend!r} (sqlite ou pgvector)")


def build_pipeline(settings: Settings) -> RagPipeline:
    embedder = build_embedder(settings)
    retriever = HybridRetriever(
        build_store(settings, embedder.dim), embedder, settings.top_k, settings.max_distance
    )
    generator = GeminiGenerator(require_key(settings), settings.gemini_chat_model)
    return RagPipeline(retriever, generator)
