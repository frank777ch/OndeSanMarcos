"""Preguntas de ejemplo para calibrar la admisión por búsqueda (HU-45)."""

from __future__ import annotations

import pytest

from app.places.directory import seed_directory
from app.rag import guardrails
from app.rag.calibrate_scope import load_examples
from app.rag.engine import RAGEngine
from app.rag.llm import TemplateLLM

EXAMPLES = load_examples()


def test_rf_45_5_el_conjunto_es_valido():
    for key in ("in_scope", "out_of_scope"):
        questions = EXAMPLES[key]
        assert len(questions) >= 15, key
        assert len(set(questions)) == len(questions), f"repetidas en {key}"
    assert not set(EXAMPLES["in_scope"]) & set(EXAMPLES["out_of_scope"])


@pytest.mark.parametrize("question", EXAMPLES["in_scope"] + EXAMPLES["out_of_scope"])
def test_rf_45_5_ninguna_pasa_por_palabras(question):
    # Si pasara por palabras, la calibración no mediría la admisión por búsqueda.
    assert not guardrails.check(question).allowed
    assert seed_directory().find(question) == []


class _LowRetriever:
    def retrieve(self, query, top_k=4):
        return []


@pytest.mark.parametrize("question", EXAMPLES["out_of_scope"])
def test_rf_45_6_lo_ajeno_se_declina_sin_algo_parecido(question):
    engine = RAGEngine(_LowRetriever(), TemplateLLM(), admit_threshold=0.70)
    assert engine.answer_with_outcome(question).outcome == "out_of_scope"
