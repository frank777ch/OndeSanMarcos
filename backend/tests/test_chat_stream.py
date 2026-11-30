"""`POST /api/chat/stream`: la respuesta por partes (HU-43)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.knowledge.corpus import Document
from app.main import create_app
from app.places.directory import PlaceDirectory
from app.rag.engine import RAGEngine, get_engine
from app.rag.llm import TemplateLLM
from app.rag.providers import RagProviderError
from app.rag.retriever import RetrievedChunk
from app.usage.recorder import UsageRecorder, get_recorder
from tests.fake_usage import FakeUsageStore

BIBLIOTECA = {
    "slug": "biblioteca-central",
    "name": "Biblioteca Central",
    "keywords": ["biblioteca central"],
    "schedule": "8:00 a 20:00",
    "lat": -12.05,
    "lng": -77.08,
}
TEXTO = "La Biblioteca Central queda en la Av. Amézaga 375."


class _Retriever:
    """Solo encuentra la biblioteca: lo demás queda bajo cualquier umbral (HU-45)."""

    def retrieve(self, query, top_k=4):
        doc = Document(id="place-biblioteca-central", title="Biblioteca", text=TEXTO, place_id="biblioteca-central")
        return [RetrievedChunk(document=doc, score=0.9 if "biblioteca" in query.lower() else 0.1)]


class ChunkedLLM(TemplateLLM):
    """Redacta en varios trozos; con `fail_after` se corta tras ese número de trozos."""

    def __init__(self, chunks=(" La Biblioteca ", "Central queda ", "en la Av. Amézaga 375. "), fail_after=None):
        self.chunks, self.fail_after = list(chunks), fail_after

    def generate(self, query, contexts, history=()):
        return "".join(self.chunks).strip()

    def generate_stream(self, query, contexts, history=()):
        for i, chunk in enumerate(self.chunks):
            if self.fail_after is not None and i == self.fail_after:
                raise RuntimeError("Gemini 500")
            yield chunk


@pytest.fixture
def store():
    return FakeUsageStore()


def _client(store, llm=None):
    app = create_app()
    engine = RAGEngine(_Retriever(), llm or ChunkedLLM(), places=PlaceDirectory(lambda: [BIBLIOTECA]))
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_recorder] = lambda: UsageRecorder(lambda: store)
    return TestClient(app)


def _events(response):
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def test_rf_43_1_rf_43_5_trozos_y_respuesta_final_igual_a_la_completa(store):
    client = _client(store)
    body = {"query": "¿dónde queda la biblioteca central?"}
    response = client.post("/api/chat/stream", json=body)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    assert response.headers["cache-control"] == "no-cache"
    events = _events(response)
    assert [e["type"] for e in events] == ["delta", "delta", "delta", "done"]
    assert "".join(e["text"] for e in events[:-1]) == " La Biblioteca Central queda en la Av. Amézaga 375. "
    # El texto final sale del mismo armado que la respuesta completa (invitación al mapa incluida).
    assert events[-1]["response"] == client.post("/api/chat", json=body).json()
    assert events[-1]["response"]["locations"][0]["id"] == "biblioteca-central"


def test_rf_43_4_fuera_de_tema_en_un_solo_trozo(store):
    events = _events(_client(store).post("/api/chat/stream", json={"query": "receta de ceviche"}))
    assert [e["type"] for e in events] == ["delta", "done"]
    assert events[0]["text"] == events[1]["response"]["answer"]
    assert events[1]["response"]["locations"] == []


def test_rf_43_4_sin_llm_en_un_solo_trozo(store):
    events = _events(_client(store, TemplateLLM()).post("/api/chat/stream", json={"query": "horario biblioteca central"}))
    assert [e["type"] for e in events] == ["delta", "done"]
    assert events[0]["text"].startswith(TEXTO)


def test_rf_43_13_mismo_cuerpo_y_mismos_limites(store):
    client = _client(store)
    assert client.post("/api/chat/stream", json={"query": ""}).status_code == 422
    history = [{"role": "user", "text": "hola"}] * 7
    assert client.post("/api/chat/stream", json={"query": "biblioteca central", "history": history}).status_code == 422


def test_rf_43_15_error_al_preparar_da_503_antes_del_flujo(store):
    class Broken:
        def prepare(self, query, history=()):
            raise RagProviderError("La base de conocimiento está vacía")

    app = create_app()
    app.dependency_overrides[get_engine] = lambda: Broken()
    app.dependency_overrides[get_recorder] = lambda: UsageRecorder(lambda: store)
    response = TestClient(app).post("/api/chat/stream", json={"query": "horario de la biblioteca"})
    assert response.status_code == 503
    assert "vacía" in response.json()["detail"]
    assert store.chats[-1]["outcome"] == "error"


def test_rf_43_14_registra_la_consulta_al_terminar(store):
    history = [
        {"role": "user", "text": "¿Dónde queda la Biblioteca Central?"},
        {"role": "assistant", "text": TEXTO},
    ]
    _client(store).post("/api/chat/stream", json={"query": "¿y a qué hora abre?", "history": history})
    row = store.chats[-1]
    assert row["outcome"] == "answered"
    assert row["place_slugs"] == ["biblioteca-central"]
    assert row["understood_query"] == "¿y a qué hora abre? (Biblioteca Central)"
    assert row["latency_ms"] >= 0


def test_rf_43_14_un_corte_del_llm_da_evento_error_y_se_registra(store):
    response = _client(store, ChunkedLLM(fail_after=1)).post("/api/chat/stream", json={"query": "biblioteca central"})
    events = _events(response)
    assert [e["type"] for e in events] == ["delta", "error"]
    assert events[-1]["message"] == "La respuesta se cortó. Inténtalo de nuevo."
    assert "Gemini" not in response.text  # sin detalle técnico
    assert store.chats[-1]["outcome"] == "error"


def test_rf_44_10_rf_44_11_done_y_registro_con_todos_los_lugares(store):
    comedor = {**BIBLIOTECA, "slug": "comedor", "name": "Comedor Universitario", "keywords": ["comedor universitario"]}
    app = create_app()
    llm = ChunkedLLM(["La Biblioteca Central ", "queda junto al Comedor Universitario."])
    engine = RAGEngine(_Retriever(), llm, places=PlaceDirectory(lambda: [BIBLIOTECA, comedor]))
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_recorder] = lambda: UsageRecorder(lambda: store)
    events = _events(TestClient(app).post("/api/chat/stream", json={"query": "¿dónde queda la biblioteca central?"}))
    assert [loc["id"] for loc in events[-1]["response"]["locations"]] == ["biblioteca-central", "comedor"]
    assert store.chats[-1]["place_slugs"] == ["biblioteca-central", "comedor"]
