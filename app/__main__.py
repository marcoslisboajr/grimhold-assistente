"""Roda o assistente com um comando só, sem Docker:

    python -m app

Faz a ingestão incremental (na primeira vez gera os embeddings; depois só o que mudou)
e sobe a API + página web em http://localhost:8000.
"""

import uvicorn

from app.config import get_settings
from app.factory import build_embedder, build_store
from app.ingest.pipeline import ingest


def main() -> None:
    settings = get_settings()
    print(f"Banco vetorial: {settings.vector_backend}")
    embedder = build_embedder(settings)
    print(f"Embeddings: {embedder.name}")
    report = ingest(settings.data_dir, build_store(settings, embedder.dim), embedder)
    print(f"Base pronta: {report.total} trechos ({report.embedded} embedados agora).")
    print("Abra http://localhost:8000")
    uvicorn.run("app.api:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
