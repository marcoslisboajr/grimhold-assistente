FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# Dependências primeiro: a camada fica em cache enquanto o pyproject não muda.
COPY pyproject.toml ./
RUN mkdir app && touch app/__init__.py && pip install . && rm -rf app

COPY app ./app
COPY scripts ./scripts
COPY eval ./eval
COPY data ./data

RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
# Ingestão incremental (só embeda o que mudou) e depois sobe a API.
CMD ["sh", "-c", "python -m scripts.ingest && uvicorn app.api:app --host 0.0.0.0 --port 8000"]
