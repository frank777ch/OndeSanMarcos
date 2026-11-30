"""Esquemas del registro de uso (`POST /api/usage`) y de las estadísticas del panel (HU-41)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

MAX_BATCH = 20


class _Event(BaseModel):
    # Solo se aceptan los campos de cada tipo (RF-41.7).
    model_config = ConfigDict(extra="forbid")


class VisitEvent(_Event):
    kind: Literal["visit"]


class PlaceViewEvent(_Event):
    kind: Literal["place_view"]
    place_id: int = Field(..., gt=0)
    origin: Literal["map", "search", "chat", "other"]


class SearchEvent(_Event):
    kind: Literal["search"]
    query: str = Field(..., min_length=1, max_length=200)
    result_count: int = Field(..., ge=0, le=10_000)
    place_id: int | None = Field(default=None, gt=0, description="Lugar elegido, si hubo.")


class RouteRequestEvent(_Event):
    kind: Literal["route_request"]
    place_id: int = Field(..., gt=0, description="Lugar de destino.")
    origin: Literal["planner", "place_card", "chat"]  # "chat": abierta desde el asistente (HU-46)
    origin_kind: Literal["my_location", "place"]


class EventViewEvent(_Event):
    kind: Literal["event_view"]
    event_id: int = Field(..., gt=0)


UsageEvent = Annotated[
    VisitEvent | PlaceViewEvent | SearchEvent | RouteRequestEvent | EventViewEvent,
    Field(discriminator="kind"),
]


class UsageBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: UUID | None = Field(default=None, description="Id aleatorio de la pestaña (no identifica a la persona).")
    events: list[UsageEvent] = Field(..., min_length=1, max_length=MAX_BATCH)


# --- estadísticas ---------------------------------------------------------------


class Kpi(BaseModel):
    value: float = Field(..., description="Valor del periodo elegido.")
    previous: float = Field(..., description="Valor del periodo anterior de igual duración.")


class UnansweredBreakdown(BaseModel):
    no_info: int
    out_of_scope: int
    error: int


class StatsRange(BaseModel):
    from_: date = Field(..., alias="from")
    to: date

    model_config = ConfigDict(populate_by_name=True)


class SummaryOut(BaseModel):
    range: StatsRange
    visits: Kpi
    queries: Kpi
    unanswered_pct: Kpi = Field(..., description="% de consultas sin respuesta (0–100).")
    unanswered: UnansweredBreakdown
    routes: Kpi = Field(..., description="Rutas calculadas en la web y trazadas por el asistente.")
    place_views: Kpi
    searches_without_results_pct: Kpi = Field(..., description="% de búsquedas sin resultado (0–100).")


class DailyPoint(BaseModel):
    date: date
    visits: int
    queries: int
    routes: int


class ActivityOut(BaseModel):
    range: StatsRange
    daily: list[DailyPoint]
    heatmap_visits: list[list[int]] = Field(..., description="7 × 24: lunes a domingo × hora de Lima.")
    heatmap_queries: list[list[int]]


class PlaceCount(BaseModel):
    place_id: int
    name: str
    count: int
    by_origin: dict[str, int] = Field(default_factory=dict)


class RouteCount(PlaceCount):
    by_origin_kind: dict[str, int] = Field(default_factory=dict)


class PlaceRef(BaseModel):
    place_id: int
    name: str


class EventCount(BaseModel):
    event_id: int
    title: str
    count: int


class RankingsOut(BaseModel):
    range: StatsRange
    places_viewed: list[PlaceCount]
    route_destinations: list[RouteCount]
    assistant_places: list[PlaceCount]
    never_mentioned: list[PlaceRef]
    events_viewed: list[EventCount]


class UnansweredQuery(BaseModel):
    query: str
    understood_query: str | None = None
    """Cómo se entendió con la conversación, si fue distinta (HU-42, RF-42.15)."""
    count: int
    outcome: str
    last_at: datetime


class EmptySearch(BaseModel):
    query: str
    count: int
    last_at: datetime


class GapsOut(BaseModel):
    range: StatsRange
    unanswered: list[UnansweredQuery]
    searches_without_results: list[EmptySearch]
