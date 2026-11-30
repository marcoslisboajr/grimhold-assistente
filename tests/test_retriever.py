from app.ingest.loaders import load_all
from app.llm.fake import FakeEmbedder
from app.retriever import HybridRetriever, Retrieved, rrf_fuse
from tests.fakes import MemoryStore


def test_rrf_rewards_items_present_in_both_lists():
    scores = rrf_fuse([["a", "b", "c"], ["c", "a", "d"]])
    assert max(scores, key=scores.get) == "a"
    assert scores["c"] > scores["b"]  # c está nas duas listas
    assert scores["d"] < scores["a"]


def test_rrf_empty():
    assert rrf_fuse([[], []]) == {}


def make_retriever(game_dir, **kw):
    emb = FakeEmbedder(dim=256)
    return HybridRetriever(MemoryStore(load_all(game_dir), emb), emb, **kw)


def test_retrieve_finds_the_right_record(game_dir):
    results = make_retriever(game_dir, top_k=3).retrieve("Quanta vida tem o Rato da Ravina?")
    # O embedder falso só conta palavras: a caçada que cita o rato pode empatar com a ficha.
    assert "monsters.json#rat" in [r.source for r in results[:2]]
    assert len(results) <= 3


def test_relevance_gate():
    r = HybridRetriever(store=None, embedder=None, max_distance=0.5)
    near = Retrieved("s", "t", "c", 0.1, distance=0.3)
    far = Retrieved("s", "t", "c", 0.1, distance=0.9)
    keyword_only = Retrieved("s", "t", "c", 0.1, distance=None)
    assert r.is_relevant([far, near])
    assert not r.is_relevant([far])
    assert not r.is_relevant([keyword_only])
    assert not r.is_relevant([])
