"""Registro anónimo de uso de la web: `POST /api/usage` (HU-41).

Público y sin login. Solo acepta los tipos de evento conocidos y sus campos (RF-41.7). No guarda
la IP ni el user agent (RF-41.8): la IP solo se usa en memoria para el límite de peticiones.
"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response

from app.schemas.usage import UsageBatch
from app.usage.rate_limit import SlidingWindowLimiter, get_usage_limiter
from app.usage.recorder import UsageRecorder, get_recorder

router = APIRouter(prefix="/api", tags=["usage"])


@router.post(
    "/usage",
    status_code=204,
    response_class=Response,
    summary="Registrar uso de la web",
    responses={
        422: {"description": "Tipo de evento desconocido, campo de más o lote de más de 20."},
        429: {"description": "Demasiadas peticiones desde este cliente."},
    },
)
def record_usage(
    batch: UsageBatch,
    request: Request,
    background: BackgroundTasks,
    limiter: SlidingWindowLimiter = Depends(get_usage_limiter),
    recorder: UsageRecorder = Depends(get_recorder),
) -> Response:
    """Guarda en segundo plano de 1 a 20 eventos de uso (visitas, fichas, búsquedas, rutas y eventos vistos)."""
    client = request.client.host if request.client else "desconocido"
    if not limiter.allow(client):
        raise HTTPException(status_code=429, detail="Demasiadas peticiones; intenta más tarde.")
    events = [event.model_dump() for event in batch.events]
    session = str(batch.session_id) if batch.session_id else None
    background.add_task(recorder.record_events, session, events)
    return Response(status_code=204)
