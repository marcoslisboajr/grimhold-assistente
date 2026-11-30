"""Monta as peças reais (Gemini + pgvector) a partir das configurações."""

from __future__ import annotations

from app.config import Settings
from app.llm.gemini import GeminiEmbedder, GeminiGenerator
from app.rag import RagPipeline
from app.retriever import HybridRetriever
from app.store import VectorStore


def require_key(settings: Settings) -> str:
    if not settings.gemini_api_key:
        raise RuntimeError("Defina GEMINI_API_KEY no arquivo .env (veja .env.example).")
    return settings.gemini_api_key


def build_embedder(settings: Settings) -> GeminiEmbedder:
    return GeminiEmbedder(require_key(settings), settings.gemini_embed_model, settings.embed_dim)


def build_store(settings: Settings) -> VectorStore:
    return VectorStore(settings.database_url, settings.embed_dim)


def build_pipeline(settings: Settings) -> RagPipeline:
    retriever = HybridRetriever(
        build_store(settings), build_embedder(settings), settings.top_k, settings.max_distance
    )
    generator = GeminiGenerator(require_key(settings), settings.gemini_chat_model)
    return RagPipeline(retriever, generator)
