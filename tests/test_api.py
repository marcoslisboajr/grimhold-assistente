import pytest
from fastapi.testclient import TestClient

from app.api import app, get_pipeline
from app.rag import Answer, Source


class StubPipeline:
    def __init__(self, answer=None, error=None):
        self.answer, self.error = answer, error
        self.questions = []

    def ask(self, question):
        self.questions.append(question)
        if self.error:
            raise self.error
        return self.answer


@pytest.fixture
def client_with():
    def make(stub):
        app.dependency_overrides[get_pipeline] = lambda: stub
        return TestClient(app)

    yield make
    app.dependency_overrides.clear()


def test_health(client_with):
    assert client_with(StubPipeline()).get("/health").json() == {"status": "ok"}


def test_ask_returns_answer_and_sources(client_with):
    stub = StubPipeline(Answer("Resposta [1].", [Source(1, "monsters.json#rat", "Rato", "...")]))
    resp = client_with(stub).post("/ask", json={"question": "  Onde fica o rato?  "})
    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == "Resposta [1]."
    assert body["sources"][0]["source"] == "monsters.json#rat"
    assert body["refused"] is False
    assert stub.questions == ["Onde fica o rato?"]


@pytest.mark.parametrize("question", ["", "oi", "x" * 501])
def test_ask_validates_length(client_with, question):
    resp = client_with(StubPipeline()).post("/ask", json={"question": question})
    assert resp.status_code == 422


def test_model_failure_becomes_502_without_leaking(client_with):
    stub = StubPipeline(error=RuntimeError("segredo interno"))
    resp = client_with(stub).post("/ask", json={"question": "pergunta válida"})
    assert resp.status_code == 502
    assert "segredo" not in resp.text


def test_index_page(client_with):
    resp = client_with(StubPipeline()).get("/")
    assert resp.status_code == 200
    assert "Grimhold" in resp.text


def test_pixel_font_is_served(client_with):
    client = client_with(StubPipeline())
    assert "Jersey 10" in client.get("/static/fonts/pixel.css").text
    assert client.get("/static/fonts/f-001.woff2").status_code == 200
