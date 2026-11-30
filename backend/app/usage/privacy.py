"""Enmascarado de datos personales y normalización de textos de uso (HU-41)."""

from __future__ import annotations

import re

from app.places.text import normalize_text

EMAIL_MASK = "[correo]"
NUMBER_MASK = "[número]"
MAX_TEXT = 500

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# 7 o más dígitos seguidos, aunque estén separados por espacios, puntos o guiones (DNI, teléfonos, códigos).
_NUMBER = re.compile(r"\d(?:[ .\-]?\d){6,}")
_NON_WORD = re.compile(r"[^\w\[\]]+")


def mask_pii(text: str) -> str:
    """Reemplaza correos y números largos por `[correo]` y `[número]` (RF-41.30)."""
    masked = _EMAIL.sub(EMAIL_MASK, text)
    masked = _NUMBER.sub(NUMBER_MASK, masked)
    return masked.strip()[:MAX_TEXT]


def normalize_query(text: str) -> str:
    """Texto para agrupar preguntas iguales: sin tildes, en minúsculas y sin signos (RF-41.20)."""
    return " ".join(_NON_WORD.sub(" ", normalize_text(text)).split())
