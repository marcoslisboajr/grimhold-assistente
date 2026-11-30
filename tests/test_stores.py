"""Os mesmos testes rodam nos dois bancos vetoriais, garantindo que são intercambiáveis.

- sqlite: sempre roda (arquivo temporário).
- pgvector: roda só se TEST_DATABASE_URL apontar para um Postgres acessível
  (no CI, um service container do GitHub Actions).
"""

import os

import pytest

from app.ingest.documents import Document
from app.ingest.pipeline import ingest
from app.llm.fake import FakeEmbedder
from app.retriever import HybridRetriever
from app.store_sqlite import SQLiteStore

DIM = 256
PG_URL = os.environ.get("TEST_DATABASE_URL")


def make_pgvector():
    if not PG_URL:
        pytest.skip("TEST_DATABASE_URL não definido")
    import psycopg

    from app.store import VectorStore

    try:
        psycopg.connect(PG_URL, connect_timeout=3).close()
    except psycopg.OperationalError:
        pytest.skip("Postgres indisponível")
    with psycopg.connect(PG_URL, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS chunks")
    return VectorStore(PG_URL, dim=DIM)


@pytest.fixture(params=["sqlite", pytest.param("pgvector", marks=pytest.mark.integration)])
def store(request, tmp_path):
    if request.param == "sqlite":
        return SQLiteStore(tmp_path / "index.sqlite3", dim=DIM)
    return make_pgvector()


def quiet(*_):
    pass


def test_ingest_is_incremental(store, game_dir):
    emb = FakeEmbedder(dim=DIM)
    first = ingest(game_dir, store, emb, log=quiet)
    assert first.embedded == first.total > 0
    second = ingest(game_dir, store, emb, log=quiet)
    assert second.embedded == 0 and second.unchanged == first.total
    assert store.count() == first.total


def test_changed_record_is_reembedded(store, game_dir):
    emb = FakeEmbedder(dim=DIM)
    ingest(game_dir, store, emb, log=quiet)
    design = game_dir / "DESIGN.md"
    design.write_text(design.read_text(encoding="utf-8") + "Nova regra.\n", encoding="utf-8")
    report = ingest(game_dir, store, emb, log=quiet)
    assert report.embedded == 1
    hits = store.keyword_search("Nova regra", 3)
    assert hits and hits[0].source == "DESIGN.md#2. Loop"


def test_changing_embedding_model_reindexes_everything(store, game_dir):
    first = ingest(game_dir, store, FakeEmbedder(dim=DIM, name="modelo-a"), log=quiet)
    same = ingest(game_dir, store, FakeEmbedder(dim=DIM, name="modelo-a"), log=quiet)
    other = ingest(game_dir, store, FakeEmbedder(dim=DIM, name="modelo-b"), log=quiet)
    assert same.embedded == 0
    assert other.embedded == first.total  # vetores de modelos diferentes não se misturam


def test_removed_records_are_deleted(store, game_dir):
    emb = FakeEmbedder(dim=DIM)
    ingest(game_dir, store, emb, log=quiet)
    (game_dir / "DESIGN.md").unlink()
    report = ingest(game_dir, store, emb, log=quiet)
    assert report.deleted == 2
    assert store.keyword_search("atividade", 5) == []


def test_keyword_search_finds_exact_names(store, game_dir):
    ingest(game_dir, store, FakeEmbedder(dim=DIM), log=quiet)
    assert store.keyword_search("Espada de Bronze", 3)[0].source == "items.json#bronze_sword"


def test_keyword_search_weights_title_above_content(store):
    store.init_schema()
    emb = FakeEmbedder(dim=DIM)
    docs = [
        Document("Promoção do Arcanista. Mestre: Krash. Arcanista arcanista.", "p#1", "Mago"),
        Document("Vocação de magia em área. Mestre: Krash.", "v#1", "Arcanista"),
    ]
    store.upsert(docs, emb.embed_documents([d.text for d in docs]))
    # O termo aparece 3x no conteúdo da promoção, mas é o TÍTULO da ficha da vocação.
    assert store.keyword_search("arcanista", 2)[0].source == "v#1"


def test_vector_search_returns_cosine_distance(store):
    store.init_schema()
    emb = FakeEmbedder(dim=DIM)
    docs = [Document("rato ravina", "a#1", "A"), Document("espada bronze", "b#2", "B")]
    store.upsert(docs, emb.embed_documents([d.text for d in docs]))
    hits = store.vector_search(emb.embed_query("rato ravina"), 2)
    assert hits[0].source == "a#1"
    assert hits[0].score == pytest.approx(0.0, abs=1e-5)  # vetor idêntico: distância 0
    assert hits[1].score > hits[0].score


def test_hybrid_retrieval(store, game_dir):
    emb = FakeEmbedder(dim=DIM)
    ingest(game_dir, store, emb, log=quiet)
    results = HybridRetriever(store, emb, top_k=3).retrieve("Quanta vida tem o Rato da Ravina?")
    top = [r.source for r in results]
    # O embedder falso só conta palavras: a caçada que cita o rato empata com a ficha dele.
    assert "monsters.json#rat" in top[:2]
    assert results[top.index("monsters.json#rat")].distance is not None  # veio das duas buscas


def test_empty_store_returns_nothing(store):
    store.init_schema()
    assert store.vector_search([1.0] * DIM, 3) == []
    assert store.keyword_search("rato", 3) == []
    assert store.keyword_search("o que é", 3) == []  # só stopwords
