"""Busca em memória com a mesma interface do VectorStore, para testes sem Postgres."""

import math
import re

from app.ingest.documents import Document
from app.store import Hit


def _cosine_distance(a, b):
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a)) or 1
    nb = math.sqrt(sum(y * y for y in b)) or 1
    return 1 - dot / (na * nb)


class MemoryStore:
    def __init__(self, docs: list[Document], embedder):
        self.docs = docs
        self.vecs = embedder.embed_documents([d.text for d in docs])

    def vector_search(self, query_vec, k):
        hits = [
            Hit(d.source, d.title, d.text, _cosine_distance(query_vec, v))
            for d, v in zip(self.docs, self.vecs, strict=True)
        ]
        return sorted(hits, key=lambda h: h.score)[:k]

    def keyword_search(self, query, k):
        words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 3}
        hits = []
        for d in self.docs:
            score = sum(1 for w in words if w in d.text.lower())
            if score:
                hits.append(Hit(d.source, d.title, d.text, float(score)))
        return sorted(hits, key=lambda h: -h.score)[:k]
