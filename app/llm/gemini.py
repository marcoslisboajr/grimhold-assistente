"""Implementação com a API do Google Gemini (plano gratuito do AI Studio)."""

from __future__ import annotations

import time

from google import genai
from google.genai import types

# A API aceita até 100 textos por chamada de embedding.
BATCH = 100


class GeminiEmbedder:
    def __init__(self, api_key: str, model: str, dim: int = 768):
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.dim = dim
        self.name = f"gemini:{model}:{dim}"

    def _embed(self, texts: list[str], task: str) -> list[list[float]]:
        vectors: list[list[float]] = []
        for i in range(0, len(texts), BATCH):
            batch = texts[i : i + BATCH]
            result = _retry(
                lambda b=batch: self.client.models.embed_content(
                    model=self.model,
                    contents=b,
                    config=types.EmbedContentConfig(task_type=task, output_dimensionality=self.dim),
                )
            )
            vectors += [e.values for e in result.embeddings]
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]


class GeminiGenerator:
    def __init__(self, api_key: str, model: str):
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def generate(self, system: str, prompt: str) -> str:
        response = _retry(
            lambda: self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    # Temperatura baixa: queremos fidelidade aos trechos, não criatividade.
                    temperature=0.1,
                ),
            )
        )
        return response.text or ""


def _retry(call, attempts: int = 5):
    """O plano grátis tem limite de requisições por minuto; esperamos e tentamos de novo."""
    for i in range(attempts):
        try:
            return call()
        except Exception as exc:  # noqa: BLE001 - o SDK usa várias classes de erro
            status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            if status not in (429, 500, 503) or i == attempts - 1:
                raise
            time.sleep(2**i * 5)
