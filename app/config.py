"""Configuração lida de variáveis de ambiente (ou do arquivo .env)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: str = ""
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    # Embeddings: "local" (fastembed, no seu PC, grátis e sem limite) ou "gemini" (API).
    embed_provider: str = "local"
    local_embed_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    gemini_embed_model: str = "gemini-embedding-001"
    gemini_embed_dim: int = 768

    # Banco vetorial: "sqlite" (arquivo local, sem Docker) ou "pgvector" (Postgres).
    vector_backend: str = "sqlite"
    sqlite_path: str = "data/index.sqlite3"
    database_url: str = "postgresql://grimhold:grimhold@localhost:5432/grimhold"

    # Busca
    top_k: int = 6
    # Distância de cosseno máxima (0 = idêntico, 2 = oposto) para um trecho contar como relevante.
    max_distance: float = 0.6

    data_dir: str = "data/raw"


@lru_cache
def get_settings() -> Settings:
    return Settings()
