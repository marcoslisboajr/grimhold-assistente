"""O tipo básico que circula pelo pipeline: um texto com a fonte de onde veio."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Document:
    text: str
    # Fonte citável, ex.: "monsters.json#rat" ou "DESIGN.md#2. Loop principal"
    source: str
    title: str = ""
    metadata: dict = field(default_factory=dict, hash=False, compare=False)

    @property
    def content_hash(self) -> str:
        """Hash do conteúdo: se o texto não mudou, o embedding também não precisa mudar."""
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()[:16]
