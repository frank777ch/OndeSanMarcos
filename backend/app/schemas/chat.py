"""Esquemas del endpoint `/api/chat`.

Reflejan exactamente el contrato que ya espera el frontend
(`src/features/chat/types/index.ts`):

    Petición:  { "query": string, "history"?: ChatTurn[] }
    Respuesta: { "answer": string, "locations": LocationResult[] }
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# Mensajes anteriores que acepta una consulta (HU-42, RF-42.13): 3 preguntas y sus respuestas.
MAX_HISTORY = 6
MAX_TURN_LENGTH = 2000


class ChatTurn(BaseModel):
    """Un mensaje anterior de la conversación abierta (HU-42)."""

    role: Literal["user", "assistant"] = Field(..., description="Quién lo escribió.")
    text: str = Field(..., min_length=1, max_length=MAX_TURN_LENGTH, description="Texto del mensaje.")


class ChatRequest(BaseModel):
    """Consulta del usuario al asistente."""

    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Pregunta del usuario en lenguaje natural.",
    )
    history: list[ChatTurn] = Field(
        default_factory=list,
        max_length=MAX_HISTORY,
        description=(
            "Últimos mensajes de la conversación abierta, del más antiguo al más reciente (HU-42). "
            "Sirven para entender preguntas de seguimiento; no se guardan."
        ),
    )


class LocationResult(BaseModel):
    """Lugar del campus devuelto como resultado de una consulta."""

    id: str = Field(..., description="Identificador estable del lugar, ej. 'rectorado'.")
    name: str = Field(..., description="Nombre legible, ej. 'Rectorado'.")
    schedule: str | None = Field(
        default=None, description="Horario de atención, si aplica."
    )


class Coordinate(BaseModel):
    """Coordenada geográfica (igual que el `Coordinate` del frontend)."""

    latitude: float = Field(..., description="Latitud en grados decimales.")
    longitude: float = Field(..., description="Longitud en grados decimales.")


class RouteInfo(BaseModel):
    """Ruta que pide la pregunta (HU-46): slugs de lugar, como `LocationResult.id`."""

    origin: str | None = Field(default=None, description="Lugar de partida, si la pregunta lo nombra.")
    destination: str = Field(..., description="Lugar de llegada.")


class ChatResponse(BaseModel):
    """Respuesta del asistente para una consulta.

    Los campos `draw_route` y `destination` implementan el enrutamiento
    automático (HU-2.3): cuando el usuario pide cómo llegar a un lugar, el
    frontend cambia a la pestaña Mapa y traza la ruta hacia `destination`.
    """

    answer: str = Field(..., description="Respuesta en lenguaje natural.")
    locations: list[LocationResult] = Field(
        default_factory=list,
        description="Lugares relacionados con la consulta (para 'Ver en mapa').",
    )
    draw_route: bool = Field(
        default=False,
        description="True si el frontend debe trazar una ruta hacia 'destination'.",
    )
    destination: Coordinate | None = Field(
        default=None,
        description="Coordenada destino cuando se solicita enrutamiento.",
    )
    route: RouteInfo | None = Field(
        default=None,
        description="Origen y destino de la ruta (HU-46): la web abre el planificador con ellos.",
    )
