"""API HTTP (FastAPI) e a página web estática."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import get_settings
from app.rag import RagPipeline

STATIC = Path(__file__).parent / "static"


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class SourceOut(BaseModel):
    n: int
    source: str
    title: str
    snippet: str


class AskResponse(BaseModel):
    answer: str
    sources: list[SourceOut]
    refused: bool


@lru_cache
def get_pipeline() -> RagPipeline:
    """Monta o pipeline real uma vez só. Nos testes, é trocado via dependency_overrides."""
    from app.factory import build_pipeline

    return build_pipeline(get_settings())


app = FastAPI(title="Grimhold Assistente", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest, pipeline: RagPipeline = Depends(get_pipeline)) -> AskResponse:
    try:
        result = pipeline.ask(req.question.strip())
    except Exception as exc:  # noqa: BLE001 - não vazar detalhes internos para o cliente
        raise HTTPException(status_code=502, detail="Falha ao consultar o modelo.") from exc
    return AskResponse(
        answer=result.answer,
        sources=[
            SourceOut(n=s.n, source=s.source, title=s.title, snippet=s.snippet)
            for s in result.sources
        ],
        refused=result.refused,
    )


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")
