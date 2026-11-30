"""Interfaces dos modelos. O resto do código só conhece estes contratos, não o provedor.

Isso permite trocar Gemini por outro provedor mexendo num arquivo só, e testar tudo
com implementações falsas (app/llm/fake.py) sem chave de API e sem rede.
"""

from __future__ import annotations

from typing import Protocol


class Embedder(Protocol):
    dim: int
    # Identifica modelo + dimensão. Entra na chave do cache: trocar de modelo reindexa tudo.
    name: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Vetores para indexar a base de conhecimento."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Vetor para a pergunta do usuário (alguns modelos tratam pergunta e documento
        de formas diferentes, por isso são dois métodos)."""
        ...


class Generator(Protocol):
    def generate(self, system: str, prompt: str) -> str: ...
