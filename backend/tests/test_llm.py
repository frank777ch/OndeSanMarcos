"""Tests del LLM mock y del armado de prompts (sin red)."""

from __future__ import annotations

from app.rag.llm import TemplateLLM, build_prompt


def test_build_prompt_includes_query_and_contexts():
    prompt = build_prompt(
        "¿dónde está la biblioteca?",
        ["La biblioteca está en la Plaza Cívica.", "   "],
    )
    assert "¿dónde está la biblioteca?" in prompt
    assert "La biblioteca está en la Plaza Cívica." in prompt


def test_template_llm_returns_top_context():
    llm = TemplateLLM()
    assert llm.generate("q", ["  primer fragmento  ", "segundo"]) == "primer fragmento"


def test_template_llm_without_context_declines():
    llm = TemplateLLM()
    out = llm.generate("q", ["", "   "])
    assert "no tengo" in out.lower()


# --- HU-42 ------------------------------------------------------------------------------------

from app.rag.llm import HISTORY_CHARS, build_rewrite_prompt  # noqa: E402


def test_rf_42_8_el_prompt_incluye_la_conversacion_recortada():
    largo = "a" * (HISTORY_CHARS + 50)
    prompt = build_prompt(
        "¿y a qué hora abre?",
        ["La Biblioteca Central abre de 8:00 a 20:00."],
        today="lunes 30 de noviembre de 2026",
        history=[("user", "¿Dónde queda la Biblioteca Central?"), ("assistant", largo)],
    )
    assert "Usuario: ¿Dónde queda la Biblioteca Central?" in prompt
    assert f"Asistente: {'a' * HISTORY_CHARS}…" in prompt
    assert largo not in prompt
    # La conversación no es fuente de datos: se sigue pidiendo responder con el contexto.
    assert "no es fuente de datos" in prompt
    assert prompt.rstrip().endswith("Responde solo con el contexto oficial anterior.")
    assert prompt.index("Conversación anterior") < prompt.index("Contexto oficial")


def test_sin_conversacion_el_prompt_no_la_menciona():
    assert "Conversación anterior" not in build_prompt("q", ["c"], today="hoy")


def test_prompt_de_reescritura():
    prompt = build_rewrite_prompt("¿y a qué hora abre?", [("user", "¿Dónde queda la Biblioteca Central?")])
    assert "Usuario: ¿Dónde queda la Biblioteca Central?" in prompt
    assert prompt.endswith("Última pregunta: ¿y a qué hora abre?")


def test_rf_42_10_template_llm_no_reescribe():
    assert TemplateLLM().rewrite_question("¿y a qué hora abre?", [("user", "biblioteca")]) is None


def test_rf_43_4_template_llm_redacta_en_un_solo_trozo():
    assert list(TemplateLLM().generate_stream("q", ["  primer fragmento  ", "segundo"])) == ["primer fragmento"]
