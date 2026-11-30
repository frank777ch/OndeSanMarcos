"""Preguntas de seguimiento (HU-42): cómo se entiende la pregunta con la conversación."""

from __future__ import annotations

from app.places.directory import PlaceDirectory
from app.rag.followup import looks_like_followup, resolve_question
from app.rag.llm import TemplateLLM


def _lugar(slug, name, keywords=()):
    return {"slug": slug, "name": name, "keywords": list(keywords), "schedule": None, "lat": -12.05, "lng": -77.08}


PLACES = PlaceDirectory(
    lambda: [
        _lugar("biblioteca-central", "Biblioteca Central", ["biblioteca central"]),
        _lugar("comedor", "Comedor Universitario", ["comedor"]),
    ]
)
HISTORY = [
    ("user", "¿Dónde queda la Biblioteca Central?"),
    ("assistant", "La Biblioteca Central queda en la Av. Amézaga 375."),
]


class Rewriter:
    """LLM falso: devuelve una reescritura fija y anota las llamadas."""

    def __init__(self, text=None, error=None):
        self.text, self.error, self.calls = text, error, []

    def generate(self, query, contexts, history=()):
        return ""

    def rewrite_question(self, query, history):
        self.calls.append((query, list(history)))
        if self.error:
            raise self.error
        return self.text


def test_sin_conversacion_la_pregunta_no_cambia():
    llm = Rewriter("otra cosa")
    assert resolve_question("¿y a qué hora abre?", [], PLACES, llm) == "¿y a qué hora abre?"
    assert llm.calls == []


def test_una_pregunta_que_nombra_un_lugar_no_se_reescribe():
    llm = Rewriter("otra cosa")
    assert resolve_question("¿dónde está el comedor?", HISTORY, PLACES, llm) == "¿dónde está el comedor?"
    assert llm.calls == []


def test_rf_42_4_el_llm_reescribe_con_la_conversacion():
    llm = Rewriter("  «horario de la Biblioteca Central»  ")
    assert resolve_question("¿y a qué hora abre?", HISTORY, PLACES, llm) == "horario de la Biblioteca Central"
    assert llm.calls == [("¿y a qué hora abre?", HISTORY)]


def test_rf_42_9_si_el_llm_falla_se_usa_la_regla_de_respaldo():
    llm = Rewriter(error=RuntimeError("429"))
    assert resolve_question("¿y a qué hora abre?", HISTORY, PLACES, llm) == "¿y a qué hora abre? (Biblioteca Central)"


def test_rf_42_9_una_reescritura_que_no_parece_pregunta_se_descarta():
    for bad in ["", "   ", "Abre de 8 a 20.\nLos sábados no abre.", "x" * 301]:
        result = resolve_question("¿y a qué hora abre?", HISTORY, PLACES, Rewriter(bad))
        assert result == "¿y a qué hora abre? (Biblioteca Central)", bad


def test_rf_42_10_sin_llm_que_reescriba_hereda_el_ultimo_lugar():
    assert (
        resolve_question("¿y a qué hora abre?", HISTORY, PLACES, TemplateLLM())
        == "¿y a qué hora abre? (Biblioteca Central)"
    )


def test_rf_42_10_hereda_el_lugar_mas_reciente_de_la_conversacion():
    history = [*HISTORY, ("user", "¿y el comedor?"), ("assistant", "El Comedor Universitario abre a las 7.")]
    assert resolve_question("¿y cuánto cuesta?", history, PLACES, TemplateLLM()) == "¿y cuánto cuesta? (Comedor Universitario)"


def test_rf_42_6_una_pregunta_completa_no_hereda_el_lugar():
    pregunta = "¿Quién ganó el partido de ayer?"
    assert resolve_question(pregunta, HISTORY, PLACES, TemplateLLM()) == pregunta


def test_rf_42_10_sin_lugar_en_la_conversacion_la_pregunta_queda_igual():
    history = [("user", "requisitos de admisión"), ("assistant", "Debes postular en línea.")]
    assert resolve_question("¿y para posgrado?", history, PLACES, TemplateLLM()) == "¿y para posgrado?"


def test_que_parece_de_seguimiento():
    assert looks_like_followup("¿Y a qué hora abre?")
    assert looks_like_followup("¿Cómo llego?")
    assert looks_like_followup("y el sábado")
    assert not looks_like_followup("¿Quién ganó el partido de ayer?")
    assert not looks_like_followup("")


# --- HU-45: el LLM puede decir que la pregunta no es de la universidad -------------------------


def test_rf_45_11_la_marca_fuera_de_tema_devuelve_off_topic():
    from app.rag.followup import OFF_TOPIC

    for text in ("FUERA_DE_TEMA", " fuera_de_tema. ", "**FUERA_DE_TEMA**"):
        assert resolve_question("receta de ceviche", HISTORY, PLACES, Rewriter(text)) is OFF_TOPIC


def test_rf_45_11_el_prompt_tiene_la_marca_y_ejemplos():
    from app.rag.llm import OFF_TOPIC_MARKER, REWRITE_PROMPT

    assert OFF_TOPIC_MARKER in REWRITE_PROMPT
    assert "receta de ceviche" in REWRITE_PROMPT
    assert "¿y a qué hora abre?" in REWRITE_PROMPT
