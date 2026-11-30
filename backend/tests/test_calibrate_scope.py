"""Calibración del umbral de admisión (HU-45, RF-45.5), con un buscador falso."""

from __future__ import annotations

from app.knowledge.corpus import Document
from app.rag.calibrate_scope import run, suggest
from app.rag.retriever import RetrievedChunk


class _Scores:
    def __init__(self, scores):
        self.scores = scores

    def retrieve(self, query, top_k=4):
        doc = Document(id="d", title="d", text="d")
        return [RetrievedChunk(document=doc, score=self.scores[query]), RetrievedChunk(document=doc, score=0.1)]


EXAMPLES = {"in_scope": ["almorzar", "imprimir"], "out_of_scope": ["ceviche", "partido"]}


def test_rf_45_5_listas_que_separan_dan_el_punto_medio():
    retriever = _Scores({"almorzar": 0.80, "imprimir": 0.74, "ceviche": 0.62, "partido": 0.58})
    report, result = run(retriever, EXAMPLES, top_k=4, floor=0.55)
    assert result.separated
    assert result.threshold == 0.68  # (0,74 + 0,62) / 2
    assert result.rejected_in == []
    assert "RAG_ADMIT_THRESHOLD=0.68" in report


def test_rf_45_5_si_se_solapan_prioriza_no_aceptar_lo_ajeno():
    retriever = _Scores({"almorzar": 0.80, "imprimir": 0.60, "ceviche": 0.66, "partido": 0.58})
    report, result = run(retriever, EXAMPLES, top_k=4, floor=0.55)
    assert not result.separated
    assert result.threshold == 0.67  # justo sobre la ajena más alta
    assert result.rejected_in == ["imprimir"]
    assert "imprimir" in report.split("Quedarían rechazadas")[1]


def test_rf_45_4_nunca_por_debajo_del_umbral_de_relevancia():
    result = suggest({"a": 0.40}, {"b": 0.20}, floor=0.55)
    assert result.threshold == 0.55
    assert result.rejected_in == ["a"]
    assert not result.separated


def test_main_sale_con_1_si_no_separa(monkeypatch, capsys, tmp_path):
    import json

    from app.rag import calibrate_scope

    path = tmp_path / "ej.json"
    path.write_text(json.dumps(EXAMPLES), encoding="utf-8")
    scores = {"almorzar": 0.80, "imprimir": 0.60, "ceviche": 0.66, "partido": 0.58}
    monkeypatch.setattr("app.rag.providers.build_retriever", lambda settings: _Scores(scores))
    assert calibrate_scope.main(["--examples", str(path)]) == 1
    out = capsys.readouterr()
    assert "Umbral sugerido" in out.out
    assert "RAG_USE_MOCK=true" in out.err  # aviso en el modo de pruebas
