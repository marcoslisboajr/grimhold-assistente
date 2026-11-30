"""Avaliação do assistente contra eval/questions.yaml.

    python -m eval.run                 # retrieval + respostas (usa a API do Gemini)
    python -m eval.run --retrieval     # só o retrieval (barato: 1 embedding por pergunta)

Métricas:
- hit@k: a fonte esperada veio entre os k trechos recuperados? Mede a BUSCA.
- acerto: a resposta contém os fatos esperados? Mede a busca + a GERAÇÃO.
- recusa correta: perguntas fora do jogo foram recusadas, e as do jogo não foram?
- citações inválidas: quantas vezes o modelo citou um trecho [n] que não existe
  (sinal de alucinação; o pipeline remove essas citações, mas contamos).
"""

from __future__ import annotations

import argparse
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.config import get_settings
from app.factory import build_pipeline

QUESTIONS = Path(__file__).parent / "questions.yaml"


def normalize(text: str) -> str:
    """Minúsculas e sem acento, para comparar 'Crítico' com 'critico'."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


@dataclass
class Result:
    question: str
    refuse_expected: bool
    hit: bool | None = None
    correct: bool | None = None
    refused: bool | None = None
    invalid_citations: int = 0


def evaluate(cases: list[dict], pipeline, retrieval_only: bool, pause: float) -> list[Result]:
    results = []
    for case in cases:
        r = Result(case["question"], bool(case.get("refuse")))
        if retrieval_only:
            contexts = pipeline.retriever.retrieve(case["question"])
            retrieved = [c.source for c in contexts]
            r.refused = not pipeline.retriever.is_relevant(contexts)
        else:
            ans = pipeline.ask(case["question"])
            retrieved = ans.retrieved
            r.refused = ans.refused
            r.invalid_citations = len(ans.invalid_citations)
            if not r.refuse_expected:
                text = normalize(ans.answer)
                r.correct = all(normalize(e) in text for e in case.get("expect", []))
        if not r.refuse_expected:
            r.hit = any(s in retrieved for s in case.get("sources", []))
        results.append(r)
        ok = r.refused if r.refuse_expected else (r.correct if r.correct is not None else r.hit)
        print(f"  [{'ok' if ok else 'FALHOU':>6}] {case['question']}")
        time.sleep(pause)  # respeita o limite por minuto do plano grátis
    return results


def pct(values: list[bool]) -> str:
    if not values:
        return "-"
    return f"{sum(values)}/{len(values)} ({100 * sum(values) / len(values):.0f}%)"


def report(results: list[Result], k: int, retrieval_only: bool) -> str:
    in_game = [r for r in results if not r.refuse_expected]
    off_topic = [r for r in results if r.refuse_expected]
    rows = [
        ("Perguntas", str(len(results))),
        (f"Retrieval hit@{k}", pct([bool(r.hit) for r in in_game])),
        ("Recusa correta (fora do jogo)", pct([bool(r.refused) for r in off_topic])),
        ("Não recusou pergunta do jogo", pct([not r.refused for r in in_game])),
    ]
    if not retrieval_only:
        rows.append(("Resposta com os fatos esperados", pct([bool(r.correct) for r in in_game])))
        rows.append(("Citações inválidas", str(sum(r.invalid_citations for r in results))))
    return "\n".join(["| Métrica | Resultado |", "|---|---|"] + [f"| {a} | {b} |" for a, b in rows])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retrieval", action="store_true", help="avalia só a busca")
    parser.add_argument("--pause", type=float, default=4.0, help="segundos entre perguntas")
    args = parser.parse_args()

    settings = get_settings()
    cases = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    print(f"Avaliando {len(cases)} perguntas...")
    results = evaluate(cases, build_pipeline(settings), args.retrieval, args.pause)
    print()
    print(report(results, settings.top_k, args.retrieval))


if __name__ == "__main__":
    main()
