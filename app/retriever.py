"""Busca híbrida: vetorial + palavra-chave, combinadas por Reciprocal Rank Fusion (RRF).

- A busca vetorial acha trechos com o mesmo *sentido* ("como ganhar dinheiro" ≈ "valor de venda").
- A busca por palavra-chave acha nomes exatos ("Rato da Ravina"), onde o embedding às vezes falha.

RRF junta as duas listas sem precisar comparar escalas de score diferentes: cada trecho
ganha 1/(k + posição) em cada lista em que aparece, e somamos. Quem aparece bem nas duas sobe.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.llm.base import Embedder
from app.store import Hit


class SearchBackend(Protocol):
    def vector_search(self, query_vec: list[float], k: int) -> list[Hit]: ...
    def keyword_search(self, query: str, k: int) -> list[Hit]: ...


@dataclass(frozen=True)
class Retrieved:
    source: str
    title: str
    content: str
    rrf: float
    # Distância de cosseno do trecho, se veio da busca vetorial (None se veio só da FTS).
    distance: float | None


def rrf_fuse(rankings: list[list[str]], k: int = 60) -> dict[str, float]:
    """Combina listas ordenadas de ids. k=60 é o valor do artigo original do RRF."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for pos, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + pos)
    return scores


class HybridRetriever:
    def __init__(
        self, store: SearchBackend, embedder: Embedder, top_k: int = 6, max_distance: float = 0.6
    ):
        self.store = store
        self.embedder = embedder
        self.top_k = top_k
        self.max_distance = max_distance

    def retrieve(self, question: str) -> list[Retrieved]:
        candidates = self.top_k * 3
        vec_hits = self.store.vector_search(self.embedder.embed_query(question), candidates)
        kw_hits = self.store.keyword_search(question, candidates)

        by_source: dict[str, Hit] = {h.source: h for h in kw_hits + vec_hits}
        distance = {h.source: h.score for h in vec_hits}
        scores = rrf_fuse([[h.source for h in vec_hits], [h.source for h in kw_hits]])

        ranked = sorted(scores, key=scores.get, reverse=True)[: self.top_k]
        return [
            Retrieved(
                by_source[s].source,
                by_source[s].title,
                by_source[s].content,
                scores[s],
                distance.get(s),
            )
            for s in ranked
        ]

    def is_relevant(self, results: list[Retrieved]) -> bool:
        """Barreira contra alucinação: se nem o trecho mais parecido está perto o bastante
        da pergunta, a base não tem a resposta e nem chamamos o LLM."""
        distances = [r.distance for r in results if r.distance is not None]
        return bool(distances) and min(distances) <= self.max_distance
