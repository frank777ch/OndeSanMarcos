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


# --- HU-44: tarjetas de todos los lugares que nombra la respuesta ------------------------------

from app.rag.engine import MAX_PLACES  # noqa: E402

LUGARES_44 = [
    _lugar("comedor", "Comedor Universitario", ["comedor universitario", "comedor"]),
    _lugar("cafe-letras", "Cafetería de Letras", ["cafeteria de letras"]),
    _lugar("rectorado", "Rectorado", ["rectorado"]),
    _lugar("biblioteca-central", "Biblioteca Central", ["biblioteca central"]),
    _lugar("fic", "Facultad de Ingeniería Civil", ["facultad de ingenieria civil"]),
    _lugar("cafe-civil", "Cafetería de la Facultad de Ingeniería Civil", ["cafeteria de la facultad de ingenieria civil"]),
    _lugar("fii", "Facultad de Ingeniería Industrial", ["facultad de ingenieria industrial", "fii"]),
    _lugar("cafe-fii", "Cafetería de Ingeniería Industrial", ["cafeteria de ingenieria industrial", "fii"]),
]


class _WritesLLM(TemplateLLM):
    """Redacta siempre el mismo texto."""

    def __init__(self, body):
        self.body = body

    def generate(self, query, contexts, history=()):
        return self.body

    def generate_stream(self, query, contexts, history=()):
        yield self.body


def _engine_44(body, chunks=None, places=LUGARES_44):
    chunks = chunks if chunks is not None else [
        RetrievedChunk(document=Document(id="doc", title="Campus", text="Datos del campus."), score=0.9)
    ]
    return RAGEngine(_FixedRetriever(chunks), _WritesLLM(body), places=PlaceDirectory(lambda: places))


def _ids44(result):
    return [loc.id for loc in result.locations]


def test_rf_44_1_rf_44_9_dos_lugares_en_la_respuesta():
    result = _engine_44("Puedes almorzar en el Comedor Universitario o en la Cafetería de Letras.").answer(
        "¿dónde puedo almorzar en el campus?"
    )
    assert _ids44(result) == ["comedor", "cafe-letras"]
    assert 'en cualquiera para ubicarlo' in result.answer


def test_rf_44_2_la_pregunta_y_la_ruta_van_primero():
    result = _engine_44("El Rectorado está frente a la Biblioteca Central.").answer("¿cómo llego al rectorado?")
    assert _ids44(result) == ["rectorado", "biblioteca-central"]
    assert result.draw_route is True
    assert 'Toca "Cómo llegar" para ver la ruta a Rectorado.' in result.answer


def test_rf_44_2_el_lugar_del_mejor_documento_va_al_final():
    chunk = RetrievedChunk(
        document=Document(id="place-rectorado", title="Rectorado", text="Sede del gobierno.", place_id="rectorado"),
        score=0.9,
    )
    result = _engine_44("Queda junto a la Biblioteca Central.", [chunk]).answer("sede del gobierno universitario")
    assert _ids44(result) == ["biblioteca-central", "rectorado"]


def test_rf_44_3_sin_repetidos():
    result = _engine_44("El Rectorado abre a las 8. El Rectorado cierra a las 16.").answer("horario del rectorado")
    assert _ids44(result) == ["rectorado"]


def test_rf_44_4_la_mencion_mas_larga():
    result = _engine_44("Ve a la Cafetería de la Facultad de Ingeniería Civil.").answer("¿dónde tomo un café en la universidad?")
    assert _ids44(result) == ["cafe-civil"]


def test_rf_44_5_sigla_ambigua_sin_pista_no_añade():
    result = _engine_44("Está en la FII, segundo piso.").answer("¿dónde está el laboratorio de la universidad?")
    assert _ids44(result) == []


def test_rf_44_5_sigla_ambigua_cuenta_si_la_pregunta_ya_apunta_a_uno():
    result = _engine_44("La FII queda junto a la FII nueva.").answer("¿dónde queda la facultad de ingeniería industrial?")
    assert _ids44(result) == ["fii"]


def test_rf_44_6_un_lugar_no_publicado_no_da_tarjeta():
    publicados = [p for p in LUGARES_44 if p["slug"] != "cafe-letras"]
    result = _engine_44("Prueba en la Cafetería de Letras.", places=publicados).answer("¿dónde tomo un café en la universidad?")
    assert _ids44(result) == []


def test_rf_44_7_mensajes_fijos_sin_tarjetas():
    sin_info = _engine_44("x", chunks=[]).answer("cómo contacto al decanato")
    assert sin_info.answer == NO_INFO_MESSAGE and sin_info.locations == []
    fuera = _engine_44("x").answer("receta de ceviche")
    assert fuera.locations == []


def test_rf_44_8_como_mucho_seis():
    texto = (
        "Comedor Universitario, Cafetería de Letras, Rectorado, Biblioteca Central, "
        "Facultad de Ingeniería Civil, Cafetería de la Facultad de Ingeniería Civil, "
        "Facultad de Ingeniería Industrial y Cafetería de Ingeniería Industrial."
    )
    result = _engine_44(texto).answer("lugares de la universidad")
    assert MAX_PLACES == 6
    assert _ids44(result) == ["comedor", "cafe-letras", "rectorado", "biblioteca-central", "fic", "cafe-civil"]


def test_rf_44_11_por_partes_trae_los_mismos_lugares():
    engine = _engine_44("Puedes almorzar en el Comedor Universitario o en la Cafetería de Letras.")
    prepared = engine.prepare("¿dónde puedo almorzar en el campus?")
    result = engine.finish(prepared, "".join(engine.generate_stream(prepared)))
    assert _ids44(result.response) == ["comedor", "cafe-letras"]


# --- HU-45: admisión por búsqueda ---------------------------------------------------------------


class _ScoredRetriever:
    """Devuelve un fragmento del comedor con un puntaje fijo y cuenta las llamadas."""

    def __init__(self, score, place_id="comedor"):
        self.score, self.place_id, self.calls = score, place_id, 0

    def retrieve(self, query, top_k=4):
        self.calls += 1
        doc = Document(id="place-comedor", title="Comedor", text="El comedor sirve almuerzos de 12 a 15.", place_id=self.place_id)
        return [RetrievedChunk(document=doc, score=self.score)]


COMEDOR_45 = _lugar("comedor", "Comedor Universitario", ["comedor universitario"])


def _engine_45(score, admit=0.70, place_id="comedor"):
    retriever = _ScoredRetriever(score, place_id)
    engine = RAGEngine(
        retriever, TemplateLLM(), score_threshold=0.55, admit_threshold=admit,
        places=PlaceDirectory(lambda: [COMEDOR_45]),
    )
    return engine, retriever


def test_rf_45_2_rf_45_9_sin_palabras_del_campus_se_admite_por_busqueda():
    assert not guardrails.check("¿dónde puedo almorzar?").allowed
    engine, retriever = _engine_45(0.75)
    result = engine.answer_with_outcome("¿dónde puedo almorzar?")
    assert result.outcome == "answered"
    assert "almuerzos" in result.response.answer
    assert [loc.id for loc in result.response.locations] == ["comedor"]
    assert retriever.calls == 1  # la búsqueda de la admisión se reutiliza


def test_rf_45_3_bajo_el_umbral_de_admision_se_declina():
    engine, _ = _engine_45(0.65)  # supera el de relevancia (0,55) pero no el de admisión (0,70)
    result = engine.answer_with_outcome("receta de ceviche")
    assert result.outcome == "out_of_scope"
    assert result.response.answer == guardrails.OUT_OF_SCOPE_MESSAGE


def test_rf_45_1_con_palabras_del_campus_no_hace_falta_el_umbral_de_admision():
    engine, _ = _engine_45(0.60)
    assert engine.answer_with_outcome("horario de la biblioteca").outcome == "answered"


def test_rf_45_4_el_umbral_de_admision_no_baja_del_de_relevancia():
    engine, _ = _engine_45(0.50, admit=0.30)
    assert engine.answer_with_outcome("¿dónde puedo almorzar?").outcome == "out_of_scope"


def test_rf_45_2_un_fragmento_de_un_lugar_despublicado_no_admite():
    engine, _ = _engine_45(0.90, place_id="lugar-viejo")
    assert engine.answer_with_outcome("¿dónde puedo almorzar?").outcome == "out_of_scope"


def test_rf_45_4_con_relevancia_mas_alta_la_admision_sube_con_ella():
    retriever = _ScoredRetriever(0.75)
    engine = RAGEngine(
        retriever, TemplateLLM(), score_threshold=0.80, admit_threshold=0.70,
        places=PlaceDirectory(lambda: [COMEDOR_45]),
    )
    # El umbral de admisión se eleva al de relevancia (0,80): no se admite.
    assert engine.answer_with_outcome("¿dónde puedo almorzar?").outcome == "out_of_scope"


def test_rf_45_10_con_la_busqueda_del_modo_sin_ia():
    from app.config import get_settings
    from app.rag.providers import build_retriever

    retriever = build_retriever(get_settings())  # bolsa de palabras (RAG_USE_MOCK)
    pregunta = "¿hay atención médica?"
    assert not guardrails.check(pregunta).allowed
    bajo = RAGEngine(retriever, TemplateLLM(), score_threshold=0.55, admit_threshold=0.70)
    assert bajo.answer_with_outcome(pregunta).outcome == "out_of_scope"
    alto = RAGEngine(retriever, TemplateLLM(), score_threshold=0.25, admit_threshold=0.25)
    assert alto.answer_with_outcome(pregunta).outcome == "answered"


class _OffTopicLLM(TemplateLLM):
    def __init__(self, rewrite):
        self.rewrite = rewrite

    def rewrite_question(self, query, history):
        return self.rewrite


CAFETERIA_45 = _lugar("cafeteria-fii", "Cafetería de la Facultad de Ingeniería Industrial", ["cafetería de ingeniería industrial"])
HISTORY_45 = [
    ("user", "¿Dónde puedo almorzar?"),
    ("assistant", "Puedes almorzar en la Cafetería de la Facultad de Ingeniería Industrial."),
]


def test_rf_45_11_con_conversacion_el_llm_puede_declinar_la_pregunta():
    retriever = _ScoredRetriever(0.9)
    engine = RAGEngine(retriever, _OffTopicLLM("FUERA_DE_TEMA"), places=PlaceDirectory(lambda: [CAFETERIA_45]))
    result = engine.answer_with_outcome("Receta de ceviche", HISTORY_45)
    assert result.outcome == "out_of_scope"
    assert result.response.answer == guardrails.OUT_OF_SCOPE_MESSAGE
    assert result.response.locations == []
    assert result.understood is None
    assert retriever.calls == 0  # ni búsqueda ni redacción


def test_rf_45_11_sin_la_marca_la_reescritura_sigue_igual():
    engine = RAGEngine(
        _ScoredRetriever(0.9, place_id="cafeteria-fii"),
        _OffTopicLLM("¿A qué hora abre la Cafetería de la Facultad de Ingeniería Industrial?"),
        places=PlaceDirectory(lambda: [CAFETERIA_45]),
    )
    result = engine.answer_with_outcome("¿y a qué hora abre?", HISTORY_45)
    assert result.outcome == "answered"
    assert result.understood.startswith("¿A qué hora abre la Cafetería")


def test_rf_45_12_tras_una_lista_la_invitacion_va_aparte():
    directory = PlaceDirectory(lambda: [COMEDOR_45])
    engine = RAGEngine(_ScoredRetriever(0.9), TemplateLLM(), places=directory)
    comedor = directory.get("comedor")
    lista = "Puedes almorzar en:\n- El Comedor Universitario.\n- Otra cafetería."
    texto = engine._compose(lista, [comedor, comedor])
    assert texto == lista + '\n\nToca "Ver en mapa" en cualquiera para ubicarlo.'
    assert engine._compose("Queda al lado.", [comedor]) == 'Queda al lado. Toca "Ver en mapa" para ubicarlo.'
    assert engine._compose("Pasos:\n1. Entra.", [comedor], (None, comedor)).endswith(
        '1. Entra.\n\nToca "Cómo llegar" para ver la ruta a Comedor Universitario.'
    )
