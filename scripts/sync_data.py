"""Copia os dados PÚBLICOS do jogo da vitrine para data/raw/.

A vitrine é só lida (a origem é aberta em modo leitura); nada nela é alterado.
Rodar quando o jogo ganhar conteúdo novo:

    python scripts/sync_data.py --source C:/dev/_vitrines/idle-vitrine
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

# Tabelas numéricas sem texto útil para responder perguntas ficam de fora.
SKIP = {"combat_rate.json"}

DEST = Path(__file__).resolve().parent.parent / "data" / "raw"


def sync(source: Path, dest: Path = DEST) -> list[str]:
    dest.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for src in sorted((source / "shared" / "data").glob("*.json")):
        if src.name in SKIP:
            continue
        shutil.copyfile(src, dest / src.name)
        copied.append(src.name)
    design = source / "docs" / "DESIGN.md"
    if design.exists():
        shutil.copyfile(design, dest / "DESIGN.md")
        copied.append("DESIGN.md")
    return copied


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("C:/dev/_vitrines/idle-vitrine"))
    args = parser.parse_args()
    files = sync(args.source)
    print(f"{len(files)} arquivos copiados para {DEST}")
