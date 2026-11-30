"""Banco vetorial local, num arquivo SQLite: o modo padrão para rodar sem Docker.

Mesma interface do VectorStore (pgvector), então o resto do sistema não sabe qual está usando.

- Vetores: guardados como blob float32. A busca é EXATA, por força bruta com numpy: todos os
  vetores numa matriz e um produto escalar contra a pergunta. Com ~3.700 vetores de 768
  dimensões (~11 MB) isso leva poucos milissegundos. Um índice aproximado (o HNSW do pgvector)
  só compensa com centenas de milhares de vetores, e troca um pouco de precisão por velocidade.
- Palavra-chave: FTS5, a busca full-text embutida no SQLite, ignorando acentos, com ranking BM25.
"""

from __future__ import annotations

import re
import sqlite3
import threading
from pathlib import Path

import numpy as np

from app.ingest.documents import Document
from app.store import Hit

# Palavras muito comuns em perguntas, que só atrapalham a busca por palavra-chave.
STOPWORDS = {
    "que",
    "qual",
    "quais",
    "como",
    "onde",
    "quem",
    "quando",
    "para",
    "por",
    "com",
    "sem",
    "uma",
    "uns",
    "umas",
    "dos",
    "das",
    "nos",
    "nas",
    "pelo",
    "pela",
    "este",
    "esta",
    "esse",
    "essa",
    "isso",
    "isto",
    "tem",
    "ter",
    "sao",
    "ser",
    "mais",
    "menos",
    "muito",
    "posso",
    "preciso",
    "consigo",
    "faco",
    "fazer",
    "dar",
    "deixa",
    "cair",
    "solta",
}


class SQLiteStore:
    def __init__(self, path: str | Path, dim: int = 768):
        self.path = Path(path)
        self.dim = dim
        self._lock = threading.Lock()
        # Cache da matriz de vetores em memória; invalidado a cada escrita.
        self._matrix: np.ndarray | None = None
        self._rows: list[tuple[str, str, str]] = []

    def connect(self) -> sqlite3.Connection:
        # Uma conexão por operação: o FastAPI atende requisições em várias threads.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self.path)

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    id           INTEGER PRIMARY KEY,
                    source       TEXT UNIQUE NOT NULL,
                    title        TEXT NOT NULL DEFAULT '',
                    content      TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    embedding    BLOB NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    title, content, tokenize = 'unicode61 remove_diacritics 2'
                );
                """
            )

    def existing_hashes(self) -> dict[str, str]:
        with self.connect() as conn:
            return dict(conn.execute("SELECT source, content_hash FROM chunks").fetchall())

    def upsert(
        self, docs: list[Document], vectors: list[list[float]], keys: list[str] | None = None
    ) -> None:
        """`keys` é a chave do cache de cada trecho (padrão: hash do conteúdo)."""
        keys = keys or [d.content_hash for d in docs]
        with self.connect() as conn:
            for doc, vec, key in zip(docs, vectors, keys, strict=True):
                blob = np.asarray(vec, dtype=np.float32).tobytes()
                row = conn.execute("SELECT id FROM chunks WHERE source = ?", (doc.source,))
                found = row.fetchone()
                if found:
                    conn.execute(
                        "UPDATE chunks SET title=?, content=?, content_hash=?, embedding=? "
                        "WHERE id=?",
                        (doc.title, doc.text, key, blob, found[0]),
                    )
                    conn.execute("DELETE FROM chunks_fts WHERE rowid = ?", (found[0],))
                    rowid = found[0]
                else:
                    rowid = conn.execute(
                        "INSERT INTO chunks (source, title, content, content_hash, embedding) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (doc.source, doc.title, doc.text, key, blob),
                    ).lastrowid
                conn.execute(
                    "INSERT INTO chunks_fts (rowid, title, content) VALUES (?, ?, ?)",
                    (rowid, doc.title, doc.text),
                )
        self._invalidate()

    def delete_missing(self, keep_sources: set[str]) -> int:
        with self.connect() as conn:
            rows = conn.execute("SELECT id, source FROM chunks").fetchall()
            gone = [rid for rid, source in rows if source not in keep_sources]
            conn.executemany("DELETE FROM chunks WHERE id = ?", [(r,) for r in gone])
            conn.executemany("DELETE FROM chunks_fts WHERE rowid = ?", [(r,) for r in gone])
        if gone:
            self._invalidate()
        return len(gone)

    def count(self) -> int:
        with self.connect() as conn:
            return conn.execute("SELECT count(*) FROM chunks").fetchone()[0]

    # --- Busca ---------------------------------------------------------------------------

    def _invalidate(self) -> None:
        with self._lock:
            self._matrix = None

    def _load(self) -> tuple[np.ndarray, list[tuple[str, str, str]]]:
        with self._lock:
            if self._matrix is None:
                with self.connect() as conn:
                    rows = conn.execute(
                        "SELECT source, title, content, embedding FROM chunks ORDER BY id"
                    ).fetchall()
                self._rows = [(s, t, c) for s, t, c, _ in rows]
                if rows:
                    m = np.stack([np.frombuffer(r[3], dtype=np.float32) for r in rows])
                    # Normaliza uma vez: depois, cosseno vira só um produto escalar.
                    m = m / (np.linalg.norm(m, axis=1, keepdims=True) + 1e-12)
                else:
                    m = np.zeros((0, self.dim), dtype=np.float32)
                self._matrix = m
            return self._matrix, self._rows

    def vector_search(self, query_vec: list[float], k: int) -> list[Hit]:
        matrix, rows = self._load()
        if not rows:
            return []
        q = np.asarray(query_vec, dtype=np.float32)
        q = q / (np.linalg.norm(q) + 1e-12)
        distances = 1.0 - matrix @ q  # distância de cosseno, igual ao operador <=> do pgvector
        top = np.argsort(distances)[:k]
        return [Hit(*rows[i], float(distances[i])) for i in top]

    def keyword_search(self, query: str, k: int) -> list[Hit]:
        terms = [t for t in re.findall(r"\w+", query.lower()) if len(t) >= 3 and t not in STOPWORDS]
        if not terms:
            return []
        # Cada termo entre aspas (o FTS5 não interpreta como operador) e unidos com OR.
        match = " OR ".join('"' + t.replace('"', "") + '"' for t in terms)
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT c.source, c.title, c.content, bm25(chunks_fts, 5.0, 1.0) AS rank
                FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid
                WHERE chunks_fts MATCH ?
                ORDER BY rank LIMIT ?
                """,
                (match, k),
            ).fetchall()
        # bm25(…, 5.0, 1.0): um termo no TÍTULO vale 5x um termo no conteúdo ("Arcanista" no
        # título da ficha da vocação pesa mais que "vocação Arcanista" no texto de uma promoção).
        # bm25 do SQLite é "quanto menor, melhor"; invertemos para manter "maior = melhor".
        return [Hit(s, t, c, -float(r)) for s, t, c, r in rows]
