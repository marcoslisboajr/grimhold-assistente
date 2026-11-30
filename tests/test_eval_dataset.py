"""Garante que o conjunto de avaliação é coerente com a base: toda fonte esperada existe e
os fatos esperados estão de fato nela. Sem isso, a avaliação poderia medir errado."""

from pathlib import Path

import pytest
import yaml

from app.ingest.chunker import chunk_documents
from app.ingest.loaders import load_all
from eval.run import normalize

ROOT = Path(__file__).resolve().parent.parent
CASES = yaml.safe_load((ROOT / "eval" / "questions.yaml").read_text(encoding="utf-8"))
IN_GAME = [c for c in CASES if not c.get("refuse")]


@pytest.fixture(scope="module")
def docs():
    return {d.source: d.text for d in chunk_documents(load_all(ROOT / "data" / "raw"))}


@pytest.mark.parametrize("case", IN_GAME, ids=[c["question"] for c in IN_GAME])
def test_expected_facts_are_in_expected_sources(case, docs):
    present = [s for s in case["sources"] if s in docs]
    assert present, f"nenhuma fonte esperada existe: {case['sources']}"
    text = normalize(" ".join(docs[s] for s in present))
    for fact in case["expect"]:
        assert normalize(fact) in text, f"'{fact}' não está em {present}"


def test_dataset_has_off_topic_questions():
    assert sum(1 for c in CASES if c.get("refuse")) >= 3
