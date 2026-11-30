from app.ingest.loaders import load_all
from app.llm.fake import FakeEmbedder, FakeGenerator
from app.rag import REFUSAL, RagPipeline, Retrieved, build_prompt, parse_citations
from app.retriever import HybridRetriever
from tests.fakes import MemoryStore


def pipeline(game_dir, reply=None, max_distance=0.95):
    emb = FakeEmbedder(dim=256)
    retriever = HybridRetriever(MemoryStore(load_all(game_dir), emb), emb, 3, max_distance)
    gen = FakeGenerator(reply)
    return RagPipeline(retriever, gen), gen


def test_build_prompt_numbers_contexts():
    ctx = [
        Retrieved("a.json#1", "A", "texto A", 0.1, 0.2),
        Retrieved("b.json#2", "B", "texto B", 0.1, 0.3),
    ]
    prompt = build_prompt("pergunta?", ctx)
    assert "[1] A — fonte: a.json#1\ntexto A" in prompt
    assert "[2] B" in prompt
    assert prompt.endswith("Pergunta: pergunta?\nResposta:")


def test_parse_citations_splits_valid_and_invalid():
    valid, invalid = parse_citations("X [1]. Y [3][1]. Z [9].", n_contexts=3)
    assert valid == [1, 3]
    assert invalid == [9]


def test_answer_cites_sources(game_dir):
    rag, gen = pipeline(game_dir, reply="O Rato da Ravina aparece na Margem do Rio [1].")
    ans = rag.ask("Onde encontro o Rato da Ravina?")
    assert not ans.refused
    assert gen.calls == 1
    assert ans.sources[0].n == 1
    assert ans.sources[0].source == ans.retrieved[0]


def test_invented_citation_is_removed(game_dir):
    rag, _ = pipeline(game_dir, reply="Resposta [1] e invenção [7].")
    ans = rag.ask("Onde encontro o Rato da Ravina?")
    assert "[7]" not in ans.answer
    assert ans.invalid_citations == [7]


def test_irrelevant_question_is_refused_without_calling_llm(game_dir):
    rag, gen = pipeline(game_dir, max_distance=0.05)
    ans = rag.ask("Qual a capital da França?")
    assert ans.refused
    assert ans.answer == REFUSAL
    assert gen.calls == 0


def test_model_saying_it_does_not_know_counts_as_refusal(game_dir):
    rag, _ = pipeline(game_dir, reply="Não sei com base na base do jogo.")
    assert rag.ask("Onde encontro o Rato da Ravina?").refused
