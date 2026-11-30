"""Ingestão: dados crus → Documents → chunks → embeddings → banco vetorial.

É incremental: a chave de cada trecho é "modelo de embedding | hash do conteúdo". Só gera
embedding do que mudou; rodar de novo sem mudanças não gera nenhum embedding. Trocar de
modelo muda todas as chaves, e a base inteira é reindexada (vetores de modelos diferentes
não são comparáveis).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.ingest.chunker import chunk_documents
from app.ingest.loaders import load_all
from app.llm.base import Embedder
from app.store import VectorStore
from app.store_sqlite import SQLiteStore


@dataclass
class IngestReport:
    total: int
    embedded: int
    unchanged: int
    deleted: int


def ingest(
    data_dir: Path | str, store: VectorStore | SQLiteStore, embedder: Embedder, log=print
) -> IngestReport:
    store.init_schema()
    chunks = chunk_documents(load_all(data_dir))
    known = store.existing_hashes()
    key = {c.source: f"{embedder.name}|{c.content_hash}" for c in chunks}
    todo = [c for c in chunks if known.get(c.source) != key[c.source]]
    log(f"{len(chunks)} trechos; {len(todo)} novos ou alterados.")

    step = 500
    for i in range(0, len(todo), step):
        batch = todo[i : i + step]
        vectors = embedder.embed_documents([c.text for c in batch])
        store.upsert(batch, vectors, [key[c.source] for c in batch])
        log(f"  indexados {min(i + step, len(todo))}/{len(todo)}")

    deleted = store.delete_missing({c.source for c in chunks})
    return IngestReport(len(chunks), len(todo), len(chunks) - len(todo), deleted)
