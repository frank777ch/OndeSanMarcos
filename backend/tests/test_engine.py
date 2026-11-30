"""Pruebas del motor RAG (pipeline completo en modo mock)."""

import pytest

from app.rag import guardrails
from app.rag.engine import NO_INFO_MESSAGE, build_engine


@pytest.fixture
def engine():
    return build_engine()


def test_answer_is_grounded_and_returns_location(engine):
    result = engine.answer("¿a qué hora abre la biblioteca?")
    assert "biblioteca" in result.answer.lower()
    assert any(loc.id == "biblioteca-central" for loc in result.locations)


def test_out_of_scope_query_is_declined(engine):
    result = engine.answer("dame una receta de ceviche")
    assert result.answer == guardrails.OUT_OF_SCOPE_MESSAGE
    assert result.locations == []


def test_in_scope_without_data_returns_no_info(engine):
    # "decanato" es del dominio (in-scope) pero no hay documento ni lugar.
    result = engine.answer("cómo contacto al decanato")
    assert result.answer == NO_INFO_MESSAGE
    assert result.locations == []


def test_query_with_keyword_detects_place(engine):
    result = engine.answer("quiero almorzar en el comedor")
    assert any(loc.id == "comedor-universitario" for loc in result.locations)


def test_incidental_place_mentions_are_excluded(engine):
    # Otros documentos mencionan "biblioteca" de pasada, pero solo la Biblioteca
    # Central es realmente relevante: no debe arrastrar facultades ni residencia.
    result = engine.answer("¿a qué hora abre la biblioteca?")
    assert [loc.id for loc in result.locations] == ["biblioteca-central"]


# --- HU-29: el motor usa el directorio de lugares -----------------------------------------------

from app.knowledge.corpus import Document  # noqa: E402
from app.places.directory import PlaceDirectory  # noqa: E402
from app.rag.engine import RAGEngine  # noqa: E402
from app.rag.llm import TemplateLLM  # noqa: E402
from app.rag.retriever import RetrievedChunk  # noqa: E402


class _FixedRetriever:
    def __init__(self, chunks):
        self.chunks = chunks

    def retrieve(self, query, top_k=4):
        return self.chunks


def _lugar(slug, name, keywords=()):
    return {"slug": slug, "name": name, "keywords": list(keywords), "schedule": None, "lat": -12.05, "lng": -77.08}


def _engine(places, chunks=()):
    return RAGEngine(_FixedRetriever(list(chunks)), TemplateLLM(), places=PlaceDirectory(lambda: places))


def test_rf_29_11_un_lugar_nuevo_se_devuelve_con_su_slug():
    engine = _engine([_lugar("quimera-tower", "Quimera Tower")])
    result = engine.answer("quiero ir a quimera tower")
    assert [loc.id for loc in result.locations] == ["quimera-tower"]


def test_rf_29_14_un_lugar_publicado_no_se_rechaza_por_estar_fuera_de_vocabulario():
    assert not guardrails.is_in_scope("dónde queda quimera tower")  # el vocabulario no lo conoce
    result = _engine([_lugar("quimera-tower", "Quimera Tower")]).answer("dónde queda quimera tower")
    assert result.answer != guardrails.OUT_OF_SCOPE_MESSAGE
    assert [loc.id for loc in result.locations] == ["quimera-tower"]


def test_rf_29_14_sin_el_lugar_la_misma_consulta_se_rechaza():
    result = _engine([]).answer("dónde queda quimera tower")
    assert result.answer == guardrails.OUT_OF_SCOPE_MESSAGE


def test_rf_29_13_los_fragmentos_de_un_lugar_despublicado_no_se_usan():
    fragmento = RetrievedChunk(
        document=Document(id="place-viejo", title="Viejo", text="Info del lugar viejo.", place_id="viejo"), score=0.9
    )
    # «viejo» ya no está entre los lugares publicados: su ficha no debe aparecer en la respuesta.
    result = _engine([_lugar("otro", "Otro lugar")], [fragmento]).answer("horario de la biblioteca")
    assert result.answer == NO_INFO_MESSAGE
    assert result.locations == []


def test_rf_29_13_los_fragmentos_de_un_lugar_publicado_si_se_usan():
    fragmento = RetrievedChunk(
        document=Document(id="place-vivo", title="Vivo", text="Info del lugar vivo.", place_id="vivo"), score=0.9
    )
    result = _engine([_lugar("vivo", "Lugar Vivo")], [fragmento]).answer("horario de la biblioteca")
    assert "Info del lugar vivo" in result.answer
    assert [loc.id for loc in result.locations] == ["vivo"]


def test_un_lugar_sin_horario_no_dice_horario_vacio():
    result = _engine([_lugar("quimera-tower", "Quimera Tower")]).answer("dónde queda quimera tower")
    assert "Horario" not in result.answer


# --- HU-42: preguntas de seguimiento -----------------------------------------------------------

BIBLIOTECA = _lugar("biblioteca-central", "Biblioteca Central", ["biblioteca central"])
COMEDOR = _lugar("comedor", "Comedor Universitario", ["comedor"])
RECTORADO = _lugar("rectorado", "Rectorado", ["rectorado"])
CONVERSACION = [
    ("user", "¿Dónde queda la Biblioteca Central?"),
    ("assistant", 'La Biblioteca Central queda en la Av. Amézaga 375. Toca "Ver en mapa" para ubicarlo.'),
]


def _chunk(slug, text):
    return RetrievedChunk(document=Document(id=f"place-{slug}", title=slug, text=text, place_id=slug), score=0.9)


class _RecordingLLM(TemplateLLM):
    """`TemplateLLM` que reescribe con un texto fijo y guarda lo que recibe `generate`."""

    def __init__(self, rewrite=None):
        self.rewrite, self.generated = rewrite, []

    def rewrite_question(self, query, history):
        return self.rewrite

    def generate(self, query, contexts, history=()):
        self.generated.append((query, list(history)))
        return super().generate(query, contexts, history)


def test_rf_42_4_rf_42_7_horario_de_seguimiento():
    llm = _RecordingLLM("¿A qué hora abre la Biblioteca Central?")
    engine = RAGEngine(
        _FixedRetriever([_chunk("biblioteca-central", "La Biblioteca Central abre de 8:00 a 20:00.")]),
        llm,
        places=PlaceDirectory(lambda: [BIBLIOTECA, COMEDOR]),
    )
    result = engine.answer_with_outcome("¿Y a qué hora abre?", CONVERSACION)
    assert result.outcome == "answered"
    assert result.understood == "¿A qué hora abre la Biblioteca Central?"
    assert "8:00 a 20:00" in result.response.answer
    assert [loc.id for loc in result.response.locations] == ["biblioteca-central"]
    # RF-42.8: la redacción recibe la conversación.
    assert llm.generated == [("¿A qué hora abre la Biblioteca Central?", CONVERSACION)]


def test_rf_42_5_sin_conversacion_la_misma_pregunta_se_rechaza():
    engine = _engine([BIBLIOTECA])
    assert engine.answer_with_outcome("¿Y a qué hora abre?").outcome == "out_of_scope"


def test_rf_42_5_rf_42_10_con_template_llm_se_entiende_heredando_el_lugar():
    engine = _engine([BIBLIOTECA], [_chunk("biblioteca-central", "La Biblioteca Central abre de 8:00 a 20:00.")])
    result = engine.answer_with_outcome("¿Y a qué hora abre?", CONVERSACION)
    assert result.outcome == "answered"
    assert result.understood == "¿Y a qué hora abre? (Biblioteca Central)"
    assert [loc.id for loc in result.response.locations] == ["biblioteca-central"]


def test_rf_42_6_cambio_de_tema_solo_muestra_el_lugar_nuevo():
    engine = _engine([BIBLIOTECA, COMEDOR], [_chunk("comedor", "El Comedor Universitario está junto a la puerta 3.")])
    result = engine.answer_with_outcome("¿Dónde está el Comedor Universitario?", CONVERSACION)
    assert result.understood is None
    assert [loc.id for loc in result.response.locations] == ["comedor"]


def test_rf_42_5_fuera_de_tema_sigue_fuera_con_conversacion():
    result = _engine([BIBLIOTECA]).answer_with_outcome("¿Quién ganó el partido de ayer?", CONVERSACION)
    assert result.outcome == "out_of_scope"
    assert result.response.locations == []


def test_rf_42_11_como_llego_de_seguimiento_traza_la_ruta():
    conversacion = [("user", "¿qué es el rectorado?"), ("assistant", "El Rectorado es la sede del gobierno universitario.")]
    result = _engine([RECTORADO, BIBLIOTECA]).answer_with_outcome("¿Y cómo llego?", conversacion)
    assert result.response.draw_route is True
    assert [loc.id for loc in result.response.locations] == ["rectorado"]
