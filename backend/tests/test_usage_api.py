"""`POST /api/usage`, registro del chat y límites (HU-41)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.usage.rate_limit import SlidingWindowLimiter, get_usage_limiter
from app.usage.recorder import UsageRecorder, get_recorder
from tests.fake_usage import FakeUsageStore


@pytest.fixture
def store():
    return FakeUsageStore()


@pytest.fixture
def limiter():
    return SlidingWindowLimiter(max_requests=3, window=60)


@pytest.fixture
def client(store, limiter):
    app = create_app()
    app.dependency_overrides[get_recorder] = lambda: UsageRecorder(lambda: store)
    app.dependency_overrides[get_usage_limiter] = lambda: limiter
    return TestClient(app)


VALID = [
    {"kind": "visit"},
    {"kind": "place_view", "place_id": 3, "origin": "search"},
    {"kind": "search", "query": "Biblioteca", "result_count": 2, "place_id": 3},
    {"kind": "route_request", "place_id": 3, "origin": "planner", "origin_kind": "my_location"},
    {"kind": "route_request", "place_id": 3, "origin": "chat", "origin_kind": "place"},  # HU-46
    {"kind": "event_view", "event_id": 9},
]


def test_rf_41_7_acepta_los_tipos_validos(client, store):
    session = str(uuid4())
    r = client.post("/api/usage", json={"session_id": session, "events": VALID})
    assert r.status_code == 204
    assert [e["kind"] for _, e in store.events] == [e["kind"] for e in VALID]
    assert all(s == session for s, _ in store.events)


@pytest.mark.parametrize(
    "event",
    [
        {"kind": "click"},
        {"kind": "visit", "ip": "1.2.3.4"},
        {"kind": "place_view", "place_id": 3, "origin": "telepatía"},
        {"kind": "place_view", "origin": "map"},
        {"kind": "search", "query": "", "result_count": 0},
        {"kind": "route_request", "place_id": 3, "origin": "mapa", "origin_kind": "place"},
    ],
)
def test_rf_41_7_rechaza_tipos_o_campos_desconocidos(client, store, event):
    assert client.post("/api/usage", json={"events": [event]}).status_code == 422
    assert store.events == []


def test_rf_41_7_lote_de_1_a_20(client):
    assert client.post("/api/usage", json={"events": []}).status_code == 422
    assert client.post("/api/usage", json={"events": [{"kind": "visit"}] * 21}).status_code == 422
    assert client.post("/api/usage", json={"events": [{"kind": "visit"}] * 20}).status_code == 204


def test_rf_41_7_campo_de_mas_en_el_lote(client):
    assert client.post("/api/usage", json={"events": [{"kind": "visit"}], "user_agent": "x"}).status_code == 422


def test_rf_41_7_limite_de_peticiones(client):
    for _ in range(3):
        assert client.post("/api/usage", json={"events": [{"kind": "visit"}]}).status_code == 204
    assert client.post("/api/usage", json={"events": [{"kind": "visit"}]}).status_code == 429


def test_rf_41_30_la_busqueda_se_guarda_enmascarada_y_normalizada(client, store):
    event = {"kind": "search", "query": "Mi DNI 70123456 Biblioteca", "result_count": 0}
    client.post("/api/usage", json={"events": [event]})
    assert store.events[0][1]["query"] == "mi dni [numero] biblioteca"


def test_rf_41_9_si_la_base_falla_responde_igual(limiter):
    app = create_app()
    app.dependency_overrides[get_recorder] = lambda: UsageRecorder(lambda: FakeUsageStore(fail=True))
    app.dependency_overrides[get_usage_limiter] = lambda: limiter
    assert TestClient(app).post("/api/usage", json={"events": [{"kind": "visit"}]}).status_code == 204


# --- registro del chat (RF-41.6) -------------------------------------------------


@pytest.fixture
def chat(store):
    app = create_app()
    app.dependency_overrides[get_recorder] = lambda: UsageRecorder(lambda: store)
    return TestClient(app)


def test_rf_41_6_registra_respuesta_con_lugares(chat, store):
    assert chat.post("/api/chat", json={"query": "horario de la biblioteca"}).status_code == 200
    row = store.chats[-1]
    assert row["outcome"] == "answered"
    assert "biblioteca-central" in row["place_slugs"]
    assert row["draw_route"] is False
    assert row["latency_ms"] >= 0
    assert row["query"] == "horario de la biblioteca"
    assert row["query_norm"] == "horario de la biblioteca"


def test_rf_41_6_registra_ruta(chat, store):
    chat.post("/api/chat", json={"query": "cómo llego al rectorado"})
    assert store.chats[-1]["draw_route"] is True
    assert store.chats[-1]["place_slugs"][0] == "rectorado"


def test_rf_41_6_registra_fuera_de_tema(chat, store):
    chat.post("/api/chat", json={"query": "receta de ceviche"})
    assert store.chats[-1]["outcome"] == "out_of_scope"
    assert store.chats[-1]["place_slugs"] == []


def test_rf_41_6_registra_sin_informacion(chat, store):
    # «decanato» es del dominio pero no hay documento ni lugar (ver test_engine).
    assert chat.post("/api/chat", json={"query": "cómo contacto al decanato"}).status_code == 200
    assert store.chats[-1]["outcome"] == "no_info"


def test_rf_41_6_registra_error(store):
    from app.rag.engine import get_engine
    from app.rag.providers import RagProviderError

    class Broken:
        def answer_with_outcome(self, query, history=()):
            raise RagProviderError("Gemini caído")

    app = create_app()
    app.dependency_overrides[get_recorder] = lambda: UsageRecorder(lambda: store)
    app.dependency_overrides[get_engine] = lambda: Broken()
    assert TestClient(app).post("/api/chat", json={"query": "horario de la biblioteca"}).status_code == 503
    assert store.chats[-1]["outcome"] == "error"


def test_rf_41_30_el_chat_se_guarda_enmascarado(chat, store):
    chat.post("/api/chat", json={"query": "mi DNI es 70123456, ¿dónde está la biblioteca?"})
    assert "70123456" not in store.chats[-1]["query"]
    assert "[número]" in store.chats[-1]["query"]


def test_rf_42_14_registra_la_pregunta_entendida_enmascarada(chat, store):
    history = [
        {"role": "user", "text": "¿Dónde queda la Biblioteca Central? mi DNI es 70123456"},
        {"role": "assistant", "text": "La Biblioteca Central queda en la Av. Amézaga 375."},
    ]
    chat.post("/api/chat", json={"query": "¿y a qué hora abre?", "history": history})
    row = store.chats[-1]
    assert row["query"] == "¿y a qué hora abre?"
    assert row["understood_query"] == "¿y a qué hora abre? (Biblioteca Central Pedro Zulen)"
    assert row["outcome"] == "answered"
    # La conversación no se guarda: ni el DNI ni la pregunta anterior están en la fila.
    assert "70123456" not in str(row)


def test_rf_42_14_sin_cambio_no_se_guarda_pregunta_entendida(chat, store):
    chat.post("/api/chat", json={"query": "horario de la biblioteca"})
    assert store.chats[-1]["understood_query"] is None


def test_rf_42_14_la_pregunta_entendida_se_enmascara():
    store = FakeUsageStore()
    UsageRecorder(lambda: store).record_chat("¿y eso?", "no_info", [], False, 10, "trámite del DNI 70123456")
    assert store.chats[-1]["understood_query"] == "trámite del DNI [número]"


def test_rf_42_14_si_solo_cambian_signos_no_se_guarda():
    store = FakeUsageStore()
    UsageRecorder(lambda: store).record_chat("¿y eso?", "no_info", [], False, 10, "Y eso")
    assert store.chats[-1]["understood_query"] is None


def test_rf_41_9_el_chat_responde_si_el_registro_falla():
    app = create_app()
    app.dependency_overrides[get_recorder] = lambda: UsageRecorder(lambda: FakeUsageStore(fail=True))
    assert TestClient(app).post("/api/chat", json={"query": "horario de la biblioteca"}).status_code == 200


# --- límite y purga ---------------------------------------------------------------


def test_limitador_por_cliente_con_ventana():
    now = [0.0]
    lim = SlidingWindowLimiter(max_requests=2, window=10, clock=lambda: now[0])
    assert lim.allow("a") and lim.allow("a")
    assert not lim.allow("a")
    assert lim.allow("b")
    now[0] = 10.0
    assert lim.allow("a")


def test_rf_41_10_purga_como_maximo_una_vez_al_dia():
    store = FakeUsageStore()
    now = [0.0]
    rec = UsageRecorder(lambda: store, clock=lambda: now[0])
    rec.record_events(None, [{"kind": "visit"}])
    rec.record_events(None, [{"kind": "visit"}])
    assert store.purges == [90]
    now[0] = 24 * 3600
    rec.record_events(None, [{"kind": "visit"}])
    assert store.purges == [90, 90]
