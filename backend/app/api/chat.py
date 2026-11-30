"""Endpoint del asistente: `POST /api/chat`.

Conecta el motor RAG con el contrato que ya consume el frontend
(`services/api/chatApi.ts`). El motor se inyecta como dependencia, lo que
facilita sustituirlo en los tests.

Cada consulta se registra para el panel de estadísticas (HU-41, RF-41.6) en segundo
plano, después de responder: un fallo del registro no afecta a la respuesta (RF-41.9).
"""

from __future__ import annotations

import time

from fastapi import APIRouter, BackgroundTasks, Depends

from app.rag.engine import RAGEngine, get_engine
from app.schemas.chat import ChatRequest, ChatResponse
from app.usage.recorder import UsageRecorder, get_recorder

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    background: BackgroundTasks,
    recorder: UsageRecorder = Depends(get_recorder),
    engine: RAGEngine = Depends(get_engine),
) -> ChatResponse:
    """Responde una consulta del usuario usando el motor RAG."""
    started = time.perf_counter()
    try:
        # La conversación solo sirve para entender la pregunta; no se guarda (HU-42, RF-42.14).
        history = [(turn.role, turn.text) for turn in request.history]
        result = engine.answer_with_outcome(request.query, history)
    except Exception:
        # El error se registra aquí mismo: la excepción corta la respuesta y las tareas en segundo plano.
        recorder.record_chat(request.query, "error", [], False, _ms(started))
        raise
    response = result.response
    background.add_task(
        recorder.record_chat,
        request.query,
        result.outcome,
        [location.id for location in response.locations],
        response.draw_route,
        _ms(started),
        result.understood,
    )
    return response


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
