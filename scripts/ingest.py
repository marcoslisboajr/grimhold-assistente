"""Popula o banco vetorial com a base de conhecimento.

python -m scripts.ingest
"""

from app.config import get_settings
from app.factory import build_embedder, build_store
from app.ingest.pipeline import ingest

if __name__ == "__main__":
    settings = get_settings()
    embedder = build_embedder(settings)
    report = ingest(settings.data_dir, build_store(settings, embedder.dim), embedder)
    print(
        f"Pronto: {report.total} trechos ({report.embedded} embedados agora, "
        f"{report.unchanged} sem mudança, {report.deleted} removidos)."
    )
