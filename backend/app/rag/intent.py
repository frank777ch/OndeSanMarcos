"""Detección de intención de navegación (HU-2.3).

Distingue cuándo el usuario pide *cómo llegar* a un lugar (queremos trazar una
ruta) de cuándo solo pregunta *por* un lugar (basta con mostrarlo). La
detección es léxica y determinista: busca verbos/locuciones de desplazamiento
sobre la consulta normalizada (sin tildes).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import TypeVar

from app.knowledge.places import normalize

T = TypeVar("T")

# Locuciones de desplazamiento, ya normalizadas (sin tildes). Se usan límites
# de palabra para evitar falsos positivos (p. ej. "ruta" dentro de "frutas").
_ROUTE_PATTERNS: tuple[str, ...] = (
    r"como\s+llego",
    r"como\s+llegar",
    r"como\s+voy",
    r"como\s+ir",
    r"como\s+puedo\s+llegar",
    r"llevame",
    r"guiame",
    r"llegar\s+a",
    r"llegar\s+al",
    r"ir\s+a",
    r"ir\s+al",
    r"ir\s+hacia",
    r"voy\s+a",
    r"quiero\s+ir",
    r"necesito\s+ir",
    r"dirigirme",
    r"ruta",
    r"rutas",
    r"camino\s+a",
    r"camino\s+hacia",
    r"trazar\s+ruta",
)

_ROUTE_REGEX = re.compile(r"\b(?:" + "|".join(_ROUTE_PATTERNS) + r")\b")


def wants_route(query: str) -> bool:
    """True si la consulta expresa intención de desplazarse a un lugar."""
    return _ROUTE_REGEX.search(normalize(query)) is not None


# --- Origen y destino (HU-46) -----------------------------------------------------------------

_WORD = re.compile(r"[a-z0-9]+")
_ARTICLES = frozenset({"el", "la", "los", "las", "lo"})
_TO = frozenset({"a", "al", "hasta", "hacia", "para"})
_FROM = frozenset({"desde", "de", "del"})


def _marker(normalized: str, start: int) -> str | None:
    """La palabra que va antes de un lugar, saltando artículos («desde la biblioteca» → «desde»)."""
    for word in reversed(_WORD.findall(normalized[:start])):
        if word not in _ARTICLES:
            return word
    return None


def split_route(query: str, spans: Sequence[tuple[int, int, T]]) -> tuple[T | None, T | None]:
    """`(origen, destino)` de una pregunta de ruta, a partir de los lugares que nombra (RF-46.2).

    `spans` son las menciones en orden (`PlaceDirectory.mention_spans`), con posiciones sobre la
    pregunta normalizada. El destino es el primer lugar tras «a/al/hasta/hacia/para»; el origen, el
    primero tras «desde/de/del», pero solo si la pregunta tiene «desde» o también un destino
    marcado: así «la cafetería de la facultad…» no toma la facultad como origen. Sin destino
    marcado, devuelve `None` y el motor usa el primer lugar de la pregunta, como antes (RF-46.3).
    """
    normalized = normalize(query)
    markers = [_marker(normalized, start) for start, _end, _item in spans]
    destination = next((item for (_s, _e, item), m in zip(spans, markers) if m in _TO), None)
    has_from = "desde" in _WORD.findall(normalized) or destination is not None
    origin = None
    if has_from:
        origin = next(
            (item for (_s, _e, item), m in zip(spans, markers) if m in _FROM and item is not destination),
            None,
        )
    return origin, destination
