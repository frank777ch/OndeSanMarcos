"""Estadísticas de uso para el panel de administración (HU-41). Requieren sesión de administrador.

Cuatro endpoints, uno por grupo de bloques del panel, para que un fallo no tumbe a los demás
(RF-41.29). Todos aceptan `from` y `to` (días de Lima, incluidos; por defecto los últimos 30 días).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Protocol

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth.dependencies import get_current_admin
from app.config import get_settings
from app.events.timeutil import LIMA
from app.rag.db import get_database
from app.schemas.usage import ActivityOut, GapsOut, RankingsOut, SummaryOut
from app.usage.stats import Period

DEFAULT_DAYS = 30
MAX_DAYS = 365

_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"description": "Falta la sesión de administrador o venció."},
    422: {"description": "Rango inválido: `from` posterior a `to` o más de 365 días."},
    503: {"description": "La base de datos no responde."},
}

router = APIRouter(prefix="/api/admin/stats", tags=["admin-stats"])


class StatsStore(Protocol):
    def usage_summary(self, period: Period) -> dict: ...
    def usage_activity(self, period: Period) -> dict: ...
    def usage_rankings(self, period: Period) -> dict: ...
    def usage_gaps(self, period: Period) -> dict: ...


def get_stats_store() -> StatsStore:
    """Base de datos de estadísticas (se reemplaza en los tests)."""
    return get_database(get_settings())


def today_lima() -> date:
    return datetime.now(LIMA).date()


def get_period(
    from_: date | None = Query(default=None, alias="from", description="Primer día (hora de Lima). Por defecto, hace 29 días."),
    to: date | None = Query(default=None, description="Último día (hora de Lima). Por defecto, hoy."),
) -> Period:
    """Rango pedido (RF-41.12)."""
    last = to or today_lima()
    first = from_ or last - timedelta(days=DEFAULT_DAYS - 1)
    if first > last:
        raise HTTPException(status_code=422, detail="`from` no puede ser posterior a `to`.")
    if (last - first).days + 1 > MAX_DAYS:
        raise HTTPException(status_code=422, detail=f"El rango no puede superar {MAX_DAYS} días.")
    return Period(first, last)


@router.get("/summary", response_model=SummaryOut, responses=_RESPONSES, summary="KPIs del periodo")
def summary(
    period: Period = Depends(get_period),
    _: str = Depends(get_current_admin),
    store: StatsStore = Depends(get_stats_store),
) -> dict:
    """Visitas, consultas, % sin respuesta, rutas, fichas abiertas y % de búsquedas sin resultado, frente al periodo anterior."""
    return store.usage_summary(period)


@router.get("/activity", response_model=ActivityOut, responses=_RESPONSES, summary="Actividad diaria y por hora")
def activity(
    period: Period = Depends(get_period),
    _: str = Depends(get_current_admin),
    store: StatsStore = Depends(get_stats_store),
) -> dict:
    """Serie diaria (con días en cero) y matrices de lunes a domingo × hora de Lima."""
    return store.usage_activity(period)


@router.get("/rankings", response_model=RankingsOut, responses=_RESPONSES, summary="Rankings de lugares, rutas y eventos")
def rankings(
    period: Period = Depends(get_period),
    _: str = Depends(get_current_admin),
    store: StatsStore = Depends(get_stats_store),
) -> dict:
    """Top 10 de lugares vistos, destinos de ruta, lugares del asistente y eventos; lugares nunca mencionados."""
    return store.usage_rankings(period)


@router.get("/gaps", response_model=GapsOut, responses=_RESPONSES, summary="Preguntas sin respuesta y búsquedas sin resultado")
def gaps(
    period: Period = Depends(get_period),
    _: str = Depends(get_current_admin),
    store: StatsStore = Depends(get_stats_store),
) -> dict:
    """Las 20 preguntas sin respuesta y búsquedas sin resultado más frecuentes del periodo."""
    return store.usage_gaps(period)
