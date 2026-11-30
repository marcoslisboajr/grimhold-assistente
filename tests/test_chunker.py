import pytest

from app.ingest.chunker import chunk_documents, split_text
from app.ingest.documents import Document


def test_short_text_is_kept_whole():
    assert split_text("curto", max_chars=100, overlap=20) == ["curto"]


def test_long_text_respects_size_and_overlaps():
    text = " ".join(f"Frase número {i}." for i in range(300))
    chunks = split_text(text, max_chars=300, overlap=50)
    assert len(chunks) > 1
    assert all(len(c) <= 300 for c in chunks)
    # Sobreposição: o começo de cada pedaço repete o fim do anterior.
    for prev, nxt in zip(chunks, chunks[1:], strict=False):
        assert nxt[:20] in prev


def test_prefers_cutting_at_sentence_boundary():
    text = ("a" * 200 + ". ") * 5
    for chunk in split_text(text, max_chars=500, overlap=50)[:-1]:
        assert chunk.endswith(".")


def test_invalid_overlap():
    with pytest.raises(ValueError):
        split_text("x" * 50, max_chars=10, overlap=10)


def test_chunk_documents_gives_unique_sources():
    doc = Document("palavra " * 500, "DESIGN.md#Longo", "Longo")
    parts = chunk_documents([doc], max_chars=400, overlap=50)
    assert len(parts) > 1
    assert parts[0].source == "DESIGN.md#Longo (parte 1)"
    assert len({p.source for p in parts}) == len(parts)
