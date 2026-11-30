"""Chunking: divide textos longos em pedaços menores, com sobreposição.

Por que dividir? O embedding de um texto enorme vira uma "média" de muitos assuntos e perde
precisão; e o prompt do LLM tem espaço limitado. Por que sobrepor? Para que uma frase
cortada na fronteira entre dois pedaços apareça inteira em pelo menos um deles.

As fichas do jogo (um item, um monstro) já são curtas e ficam inteiras; na prática só as
seções longas do documento de design são divididas.
"""

from __future__ import annotations

from dataclasses import replace

from app.ingest.documents import Document


def split_text(text: str, max_chars: int = 1200, overlap: int = 200) -> list[str]:
    """Divide em pedaços de até `max_chars`, cortando de preferência em parágrafo ou frase."""
    if overlap >= max_chars:
        raise ValueError("overlap precisa ser menor que max_chars")
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            # Procura o melhor ponto de corte na segunda metade da janela.
            window = text[start:end]
            for sep in ("\n\n", "\n", ". "):
                cut = window.rfind(sep)
                if cut > max_chars // 2:
                    end = start + cut + len(sep)
                    break
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = end - overlap
    return [c for c in chunks if c]


def chunk_documents(
    docs: list[Document], max_chars: int = 1200, overlap: int = 200
) -> list[Document]:
    out: list[Document] = []
    for doc in docs:
        parts = split_text(doc.text, max_chars, overlap)
        if len(parts) == 1:
            out.append(doc)
            continue
        for i, part in enumerate(parts, start=1):
            out.append(
                replace(
                    doc,
                    text=part,
                    source=f"{doc.source} (parte {i})",
                    metadata={**doc.metadata, "part": i, "parts": len(parts)},
                )
            )
    return out
