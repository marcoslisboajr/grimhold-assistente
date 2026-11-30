# Grimhold Assistente — Design

Assistente com IA que responde dúvidas de jogadores do **Grimhold Idle** (MMO idle de navegador) usando RAG (Retrieval-Augmented Generation), citando as fontes.

## Objetivo

Projeto de portfólio que demonstra, de forma didática, um sistema real de LLM em Python: ingestão, embeddings, banco vetorial, busca híbrida, geração com citações, avaliação de qualidade, testes, Docker e CI.

## Decisões

| Tema | Escolha | Motivo |
|---|---|---|
| Linguagem | Python 3.12+ | Requisito das vagas |
| API | FastAPI | Tipada, async, OpenAPI grátis |
| LLM | Gemini 3.5 Flash-Lite (plano grátis) | Custo zero, sem GPU |
| Embeddings | Gemini `gemini-embedding-001` (saída reduzida a 768 dims) | Mesmo provedor, uma chave só |
| Banco vetorial | Postgres + pgvector (HNSW, cosseno) | Padrão de mercado, SQL conhecido |
| Busca | Híbrida: vetor + full-text do Postgres, fundidas por RRF | Nomes próprios de itens falham só com vetor |
| Interface | HTML estático servido pela API | Mínimo necessário |

## Arquitetura

```
data/raw/*.json, *.md  ──►  ingest (loaders → chunker)  ──►  embedder (Gemini, cache por hash)
                                                                  │
                                                                  ▼
pergunta ──► embed ──► retriever (pgvector + FTS, RRF) ──►  Postgres/pgvector
                            │
                            ▼
                 prompt com trechos numerados ──► Gemini Flash ──► resposta + [n] ──► fontes
```

### Componentes (`app/`)

- `config.py` — settings via pydantic-settings (`.env`).
- `ingest/loaders.py` — converte cada registro JSON do jogo (itens, monstros, profissões, vocações, hunts…) em um `Document(text, source, metadata)` legível. Markdown vira documentos por seção.
- `ingest/chunker.py` — divide textos longos por tamanho com sobreposição; registros curtos ficam inteiros.
- `llm/base.py` — interfaces `Embedder` e `Generator` (Protocol). `llm/gemini.py` implementa; `llm/fake.py` implementa determinístico para testes/CI sem chave.
- `store.py` — esquema, upsert e consultas no pgvector (vetorial e FTS).
- `retriever.py` — busca híbrida com Reciprocal Rank Fusion e limiar mínimo.
- `rag.py` — monta prompt, chama LLM, extrai citações `[n]`, recusa quando não há contexto relevante.
- `api.py` — `POST /ask`, `GET /health`, serve `static/index.html`.
- `scripts/sync_data.py` — copia (somente leitura) os dados públicos da vitrine `idle-vitrine` para `data/raw/`. A vitrine nunca é alterada.
- `scripts/ingest.py` — CLI que popula o banco.

### Anti-alucinação

1. Resposta só com base nos trechos; prompt exige citação `[n]` por afirmação.
2. Se nenhum trecho passa o limiar de relevância, responde "Não encontrei isso na base do jogo" sem chamar o LLM.
3. Citações inexistentes são removidas e contadas na avaliação.

## Testes

- Unitários (pytest): loaders, chunker, RRF, montagem de prompt, parsing de citações, API com dependências falsas.
- Integração: store contra Postgres real (service container no CI; marcados `integration`).
- Nenhum teste chama a API do Gemini.

## Avaliação (`eval/`)

`eval/questions.yaml` com ~25 perguntas: respostas esperadas (palavras-chave + fonte esperada) e perguntas fora do escopo que devem ser recusadas. `eval/run.py` mede:
- **hit rate @k** do retrieval (a fonte esperada veio no top-k?);
- **acerto de palavras-chave** na resposta;
- **recusa correta** em perguntas fora do jogo;
- **citações válidas**.
Resultado em tabela no README.

## Infra

- `docker-compose.yml`: `db` (pgvector/pgvector:pg16) + `api` (ingere no primeiro start se a tabela estiver vazia).
- `.env.example` com `GEMINI_API_KEY=`; `.env` no `.gitignore`, junto de pastas/arquivos de ferramentas de IA.
- GitHub Actions: ruff + pytest (com Postgres service).

## Mudanças após a implementação

- **Banco vetorial local (SQLite + numpy + FTS5)** como padrão: o Docker não roda na máquina de desenvolvimento. O pgvector continua no docker-compose e é testado no CI.
- **Embeddings locais (fastembed, `paraphrase-multilingual-MiniLM-L12-v2`, 384 dims)**: o plano grátis do Gemini limita os embeddings a 1.000 por dia, e a base tem ~3.700 trechos. O Gemini ficou só para a geração (`gemini-3.5-flash-lite`).
- **Qualidade da busca**: o peso do título na busca full-text e a troca de "de ouro" por "moedas" nas fichas levaram o hit@6 de 91% para 100%.
