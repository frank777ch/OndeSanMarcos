"""Preguntas de seguimiento (HU-42).

Antes de los guardrails, el motor convierte la pregunta en una que se entiende sola usando la
conversación abierta: «¿y a qué hora abre?» después de hablar de la Biblioteca Central pasa a ser
una pregunta sobre la Biblioteca Central.

1. Sin conversación, o si la pregunta nombra un lugar, se usa tal cual.
2. Si no, el LLM la reescribe (RF-42.4). La reescritura se valida: un LLM puede responder en vez
   de reescribir, y eso no debe entrar a los guardrails como pregunta.
3. Si no hay LLM que reescriba o falla (RF-42.9, 42.10), una regla simple: si la pregunta parece de
   seguimiento, hereda el último lugar nombrado en la conversación.

El LLM también puede decir que la pregunta no es de la universidad (HU-45): entonces se devuelve
`OFF_TOPIC` y el motor la declina sin buscar. Sin esto, «receta de ceviche» después de hablar de
cafeterías se «completaba» con una cafetería y pasaba los guardrails por el nombre.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence

from app.knowledge.places import CampusPlace, normalize
from app.places.directory import PlaceDirectory
from app.rag.llm import OFF_TOPIC_MARKER, LLMProvider, Turn

logger = logging.getLogger(__name__)

# Tope de la pregunta reescrita: una pregunta cabe de sobra; algo más largo es una respuesta.
MAX_REWRITE_CHARS = 300
# En la regla de respaldo, una pregunta de hasta estas palabras se trata como de seguimiento.
FOLLOWUP_MAX_WORDS = 4

_WORD = re.compile(r"\w+")

OFF_TOPIC = object()
"""Lo que devuelve `resolve_question` cuando el LLM dice que la pregunta no es de la universidad."""


def resolve_question(
    query: str,
    history: Sequence[Turn],
    places: PlaceDirectory,
    llm: LLMProvider,
) -> str | object:
    """La pregunta que usa el motor (la original o la reescrita), u `OFF_TOPIC`."""
    if not history or places.find(query):
        return query
    try:
        rewritten = _valid_rewrite(llm.rewrite_question(query, history))
    except Exception as exc:  # noqa: BLE001 - un fallo del proveedor no debe cortar la respuesta (RF-42.9)
        logger.warning("No se pudo reescribir la pregunta de seguimiento: %s", exc)
        rewritten = None
    return rewritten or _inherit_place(query, history, places)


def _valid_rewrite(text: str | None) -> str | object | None:
    """La reescritura limpia, `OFF_TOPIC`, o `None` si no parece una pregunta."""
    if not text:
        return None
    clean = text.strip().strip('"«»“”').strip()
    if clean.strip(" .*`").upper() == OFF_TOPIC_MARKER:
        return OFF_TOPIC
    if not clean or "\n" in clean or len(clean) > MAX_REWRITE_CHARS:
        return None
    return clean


def looks_like_followup(query: str) -> bool:
    """«¿Y a qué hora abre?» o «¿Cómo llego?»: empieza por «y» o es muy corta."""
    words = _WORD.findall(normalize(query))
    return bool(words) and (words[0] == "y" or len(words) <= FOLLOWUP_MAX_WORDS)


def _inherit_place(query: str, history: Sequence[Turn], places: PlaceDirectory) -> str:
    """Regla de respaldo: añade el último lugar de la conversación a una pregunta de seguimiento.

    Solo con preguntas que parecen de seguimiento: heredar el lugar en cualquiera haría pasar los
    guardrails a «¿quién ganó el partido de ayer?» por el nombre añadido.
    """
    if not looks_like_followup(query):
        return query
    place = _last_place(history, places)
    return f"{query} ({place.name})" if place else query


def _last_place(history: Sequence[Turn], places: PlaceDirectory) -> CampusPlace | None:
    for _role, text in reversed(history):
        found = places.find(text)
        if found:
            return found[0]
    return None
