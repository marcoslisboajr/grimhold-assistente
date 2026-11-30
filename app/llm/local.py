"""Embeddings locais com fastembed (ONNX Runtime, sem PyTorch): grátis, offline e sem limite.

Na primeira execução o modelo (~220 MB) é baixado e fica em cache. Depois, gerar os embeddings
da base inteira (~3.700 trechos) leva alguns minutos numa CPU comum.

Modelo padrão: paraphrase-multilingual-MiniLM-L12-v2 (384 dimensões), treinado para
similaridade de frases em 50+ idiomas, incluindo português. É simétrico: pergunta e documento
passam pelo mesmo caminho (modelos como o e5 exigiriam prefixos "query:" e "passage:").
"""

from __future__ import annotations


class LocalEmbedder:
    def __init__(self, model: str, batch_size: int = 64):
        from fastembed import TextEmbedding  # import tardio: só carrega quando for usar

        self.model = TextEmbedding(model_name=model)
        self.batch_size = batch_size
        self.dim = next(
            m["dim"] for m in TextEmbedding.list_supported_models() if m["model"] == model
        )
        self.name = f"local:{model}:{self.dim}"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self.model.embed(texts, batch_size=self.batch_size)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self.model.embed([text]))).tolist()
