"""Modelos falsos e determinísticos, para testes e para o CI rodar sem chave de API.

O FakeEmbedder usa "hashing trick": cada palavra soma 1 numa posição do vetor escolhida
pelo hash dela. Não entende sinônimos, mas textos com palavras em comum ficam próximos,
o que basta para testar o pipeline de ponta a ponta.
"""

from __future__ import annotations

import hashlib
import math
import re


class FakeEmbedder:
    def __init__(self, dim: int = 768, name: str = "fake"):
        self.dim = dim
        self.name = f"{name}:{dim}"

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for word in re.findall(r"\w+", text.lower()):
            h = int(hashlib.md5(word.encode()).hexdigest(), 16)
            v[h % self.dim] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class FakeGenerator:
    """Devolve uma resposta fixa (ou a primeira linha do trecho [1]) e guarda o último prompt."""

    def __init__(self, reply: str | None = None):
        self.reply = reply
        self.last_prompt: str | None = None
        self.calls = 0

    def generate(self, system: str, prompt: str) -> str:
        self.calls += 1
        self.last_prompt = prompt
        if self.reply is not None:
            return self.reply
        match = re.search(r"\[1\][^\n]*\n(.+)", prompt)
        return f"{match.group(1).strip()} [1]" if match else "Não sei."
