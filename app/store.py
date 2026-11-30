"""Banco vetorial: Postgres + pgvector.

Uma tabela só, `chunks`, guarda o texto, a fonte, o embedding e um tsvector para busca
por palavra-chave. Dois índices:
- HNSW no embedding (busca aproximada de vizinhos mais próximos por distância de cosseno);
- GIN no tsvector (busca full-text, boa para nomes próprios como "Espada de Bronze").
"""

from __future__ import annotations

from dataclasses import dataclass

import psycopg
from pgvector.psycopg import register_vector

from app.ingest.documents import Document


@dataclass(frozen=True)
class Hit:
    source: str
    title: str
    content: str
    # Para busca vetorial: distância de cosseno (menor = mais parecido). Para FTS: rank.
    score: float


class VectorStore:
    def __init__(self, database_url: str, dim: int = 768):
        self.url = database_url
        self.dim = dim

    def connect(self) -> psycopg.Connection:
        conn = psycopg.connect(self.url, autocommit=True)
        register_vector(conn)
        return conn

    def init_schema(self) -> None:
        # A extensão precisa existir antes de register_vector conhecer o tipo "vector".
        with psycopg.connect(self.url, autocommit=True) as conn:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        with self.connect() as conn:
            conn.execute(
                f"""
                CREATE TABLE IF NOT EXISTS chunks (
                    id           BIGSERIAL PRIMARY KEY,
                    source       TEXT UNIQUE NOT NULL,
                    title        TEXT NOT NULL DEFAULT '',
                    content      TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    embedding    vector({int(self.dim)}) NOT NULL,
                    tsv tsvector GENERATED ALWAYS AS
                        (setweight(to_tsvector('portuguese', title), 'A') ||
                         setweight(to_tsvector('portuguese', content), 'B')) STORED
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON chunks "
                "USING hnsw (embedding vector_cosine_ops)"
            )
            conn.execute("CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (tsv)")

    def existing_hashes(self) -> dict[str, str]:
        """source → hash do conteúdo já indexado. Usado para não reembedar o que não mudou."""
        with self.connect() as conn:
            return dict(conn.execute("SELECT source, content_hash FROM chunks").fetchall())

    def upsert(
        self, docs: list[Document], vectors: list[list[float]], keys: list[str] | None = None
    ) -> None:
        """`keys` é a chave do cache de cada trecho (padrão: hash do conteúdo)."""
        keys = keys or [d.content_hash for d in docs]
        with self.connect() as conn, conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO chunks (source, title, content, content_hash, embedding)
                VALUES (%s, %s, %s, %s, %s::vector)
                ON CONFLICT (source) DO UPDATE SET
                    title = EXCLUDED.title, content = EXCLUDED.content,
                    content_hash = EXCLUDED.content_hash, embedding = EXCLUDED.embedding
                """,
                [
                    (d.source, d.title, d.text, key, v)
                    for d, v, key in zip(docs, vectors, keys, strict=True)
                ],
            )

    def delete_missing(self, keep_sources: set[str]) -> int:
        """Remove trechos cuja fonte sumiu da base (ex.: item removido do jogo)."""
        with self.connect() as conn:
            current = {r[0] for r in conn.execute("SELECT source FROM chunks").fetchall()}
            gone = list(current - keep_sources)
            if gone:
                conn.execute("DELETE FROM chunks WHERE source = ANY(%s)", (gone,))
            return len(gone)

    def count(self) -> int:
        with self.connect() as conn:
            return conn.execute("SELECT count(*) FROM chunks").fetchone()[0]

    def vector_search(self, query_vec: list[float], k: int) -> list[Hit]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT source, title, content, embedding <=> %s::vector AS distance
                FROM chunks ORDER BY distance LIMIT %s
                """,
                (query_vec, k),
            ).fetchall()
        return [Hit(*r) for r in rows]

    def keyword_search(self, query: str, k: int) -> list[Hit]:
        # Junta as palavras da pergunta com OU: a pergunta tem palavras que o trecho não tem.
        with self.connect() as conn:
            rows = conn.execute(
                """
                WITH q AS (
                    SELECT to_tsquery('portuguese', coalesce(nullif(
                        array_to_string(tsvector_to_array(to_tsvector('portuguese', %s)), ' | '),
                    ''), 'zzzvazio')) AS query
                )
                SELECT source, title, content, ts_rank(tsv, q.query) AS rank
                FROM chunks, q
                WHERE tsv @@ q.query
                ORDER BY rank DESC LIMIT %s
                """,
                (query, k),
            ).fetchall()
        return [Hit(*r) for r in rows]
