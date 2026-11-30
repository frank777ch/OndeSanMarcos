"""Calibra el umbral de admisión de preguntas sin palabras del campus (HU-45).

Uso: `./scripts/dev.sh calibrate-scope` (o `python -m app.rag.calibrate_scope`).

Busca cada pregunta de `scope_examples.json` con el mismo buscador que el asistente y anota el
mejor puntaje. Sugiere el umbral que separa las preguntas del campus de las ajenas; si se solapan,
prioriza no aceptar las ajenas y lista las del campus que quedarían rechazadas (RF-45.5, pregunta
abierta 2). Solo lee: no escribe en la base. Con los embeddings reales gasta una consulta de
embeddings por pregunta (unas 40), no respuestas del LLM.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.config import get_settings
from app.rag.retriever import SupportsRetrieve

EXAMPLES_PATH = Path(__file__).with_name("scope_examples.json")
# Margen sobre la pregunta ajena más parecida cuando las listas se solapan.
OVERLAP_MARGIN = 0.01


def load_examples(path: Path = EXAMPLES_PATH) -> dict[str, list[str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {"in_scope": list(data["in_scope"]), "out_of_scope": list(data["out_of_scope"])}


def best_score(retriever: SupportsRetrieve, question: str, top_k: int) -> float:
    chunks = retriever.retrieve(question, top_k)
    return max((chunk.score for chunk in chunks), default=0.0)


@dataclass(frozen=True)
class Calibration:
    threshold: float
    separated: bool
    min_in: float
    max_out: float
    rejected_in: list[str]
    """Preguntas del campus que quedarían rechazadas con `threshold`."""


def suggest(
    in_scores: dict[str, float], out_scores: dict[str, float], floor: float
) -> Calibration:
    """Umbral sugerido: a mitad de camino si las listas separan; si no, justo sobre la ajena más alta.

    Nunca por debajo de `floor` (el umbral de relevancia, RF-45.4).
    """
    min_in = min(in_scores.values(), default=0.0)
    max_out = max(out_scores.values(), default=0.0)
    separated = min_in > max_out
    raw = (min_in + max_out) / 2 if separated else max_out + OVERLAP_MARGIN
    threshold = round(max(raw, floor), 3)
    rejected = sorted((q for q, s in in_scores.items() if s < threshold), key=lambda q: in_scores[q])
    return Calibration(threshold, separated and not rejected, min_in, max_out, rejected)


def _table(title: str, scores: dict[str, float]) -> str:
    lines = [title]
    for question, score in sorted(scores.items(), key=lambda item: -item[1]):
        lines.append(f"  {score:.3f}  {question}")
    return "\n".join(lines)


def run(retriever: SupportsRetrieve, examples: dict[str, list[str]], *, top_k: int, floor: float) -> tuple[str, Calibration]:
    in_scores = {q: best_score(retriever, q, top_k) for q in examples["in_scope"]}
    out_scores = {q: best_score(retriever, q, top_k) for q in examples["out_of_scope"]}
    result = suggest(in_scores, out_scores, floor)
    report = [
        _table("Del campus (deben admitirse):", in_scores),
        "",
        _table("Ajenas (deben declinarse):", out_scores),
        "",
        f"Mínimo del campus: {result.min_in:.3f} · máximo de las ajenas: {result.max_out:.3f}",
        f"Umbral sugerido: RAG_ADMIT_THRESHOLD={result.threshold}",
    ]
    if result.separated:
        report.append("Las listas se separan: todas las del campus se admiten y ninguna ajena.")
    else:
        report.append(
            "Las listas se solapan: el umbral prioriza no aceptar las ajenas. "
            f"Quedarían rechazadas {len(result.rejected_in)} del campus:"
        )
        report.extend(f"  - {q}" for q in result.rejected_in)
    return "\n".join(report), result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Calibra RAG_ADMIT_THRESHOLD (HU-45).")
    parser.add_argument("--examples", type=Path, default=EXAMPLES_PATH, help="JSON de preguntas de ejemplo.")
    args = parser.parse_args(argv)

    settings = get_settings()
    if settings.rag_use_mock:
        print(
            "Aviso: RAG_USE_MOCK=true. Los puntajes son de la bolsa de palabras del modo de pruebas y "
            "no sirven para fijar el umbral real.",
            file=sys.stderr,
        )
    from app.rag.providers import build_retriever

    try:
        report, result = run(
            build_retriever(settings),
            load_examples(args.examples),
            top_k=settings.rag_top_k,
            floor=settings.rag_score_threshold,
        )
    finally:
        _close_database(settings)
    print(report)
    return 0 if result.separated else 1


def _close_database(settings) -> None:
    """Cierra el pool de la base antes de salir (si no, Python avisa al terminar)."""
    if settings.rag_use_mock or not settings.database_url:
        return
    from app.rag.db import get_database

    try:
        get_database(settings).close()
    except Exception:  # noqa: BLE001 - solo es limpieza
        pass


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
