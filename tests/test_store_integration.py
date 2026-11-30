"""Testa o pgvector de verdade. Roda só se TEST_DATABASE_URL apontar para um Postgres
acessível (no CI, um service container; localmente, `docker compose up db`)."""

import os

import psycopg
import pytest

from app.ingest.pipeline import ingest
from app.llm.fake import FakeEmbedder
from app.retriever import HybridRetriever
from app.store import VectorStore

pytestmark = pytest.mark.integration

URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture
def store():
    if not URL:
        pytest.skip("TEST_DATABASE_URL não definido")
    try:
        psycopg.connect(URL, connect_timeout=3).close()
    except psycopg.OperationalError:
        pytest.skip("Postgres indisponível")
    s = VectorStore(URL, dim=256)
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS chunks")
    return s


def test_ingest_is_incremental(store, game_dir):
    emb = FakeEmbedder(dim=256)
    first = ingest(game_dir, store, emb, log=lambda *_: None)
    assert first.embedded == first.total > 0
    second = ingest(game_dir, store, emb, log=lambda *_: None)
    assert second.embedded == 0 and second.unchanged == first.total
    assert store.count() == first.total


def test_removed_records_are_deleted(store, game_dir):
    emb = FakeEmbedder(dim=256)
    ingest(game_dir, store, emb, log=lambda *_: None)
    (game_dir / "DESIGN.md").unlink()
    report = ingest(game_dir, store, emb, log=lambda *_: None)
    assert report.deleted == 2


def test_hybrid_search_on_pgvector(store, game_dir):
    emb = FakeEmbedder(dim=256)
    ingest(game_dir, store, emb, log=lambda *_: None)
    assert store.keyword_search("Espada de Bronze", 3)[0].source == "items.json#bronze_sword"
    results = HybridRetriever(store, emb, top_k=3).retrieve("Onde aparece o Rato da Ravina?")
    assert results[0].source == "monsters.json#rat"
