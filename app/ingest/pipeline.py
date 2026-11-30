"""Ingestão: dados crus → Documents → chunks → embeddings → pgvector.

É incremental: compara o hash do conteúdo de cada chunk com o que já está no banco e só
gera embedding do que mudou. Rodar de novo sem mudanças não gasta nenhuma chamada de API.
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
    todo = [c for c in chunks if known.get(c.source) != c.content_hash]
    log(f"{len(chunks)} trechos; {len(todo)} novos ou alterados.")

    step = 500
    for i in range(0, len(todo), step):
        batch = todo[i : i + step]
        store.upsert(batch, embedder.embed_documents([c.text for c in batch]))
        log(f"  indexados {min(i + step, len(todo))}/{len(todo)}")

    deleted = store.delete_missing({c.source for c in chunks})
    return IngestReport(len(chunks), len(todo), len(chunks) - len(todo), deleted)
