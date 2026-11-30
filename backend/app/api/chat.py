"""Endpoint del asistente: `POST /api/chat`.

Conecta el motor RAG con el contrato que ya consume el frontend
(`services/api/chatApi.ts`). El motor se inyecta como dependencia, lo que
facilita sustituirlo en los tests.

Cada consulta se registra para el panel de estadísticas (HU-41, RF-41.6) en segundo
plano, después de responder: un fallo del registro no afecta a la respuesta (RF-41.9).
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import StreamingResponse

from app.rag.engine import EngineAnswer, RAGEngine, get_engine
from app.schemas.chat import ChatRequest, ChatResponse
from app.usage.recorder import UsageRecorder, get_recorder

router = APIRouter(prefix="/api", tags=["chat"])
logger = logging.getLogger(__name__)

STREAM_ERROR_MESSAGE = "La respuesta se cortó. Inténtalo de nuevo."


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


@router.post(
    "/chat/stream",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": (
                "Respuesta por partes (HU-43), una línea JSON por evento: "
                '`{"type": "delta", "text"}` por cada trozo, `{"type": "done", "response": ChatResponse}` '
                'al terminar o `{"type": "error", "message"}` si se corta a mitad.'
            ),
            "content": {"application/x-ndjson": {}},
        },
        503: {"description": "Proveedor no configurado o base de conocimiento vacía (antes de empezar)."},
    },
)
def chat_stream(
    request: ChatRequest,
    recorder: UsageRecorder = Depends(get_recorder),
    engine: RAGEngine = Depends(get_engine),
) -> StreamingResponse:
    """Como `POST /api/chat`, pero el texto llega a medida que se redacta (HU-43).

    Todo lo previo a redactar se hace antes de responder: sus errores siguen siendo 503 (RF-43.15).
    """
    started = time.perf_counter()
    history = [(turn.role, turn.text) for turn in request.history]
    try:
        prepared = engine.prepare(request.query, history)
    except Exception:
        recorder.record_chat(request.query, "error", [], False, _ms(started))
        raise

    def events() -> Iterator[str]:
        result: EngineAnswer | None = prepared.early
        parts: list[str] = []
        failed = False
        try:
            if result is None:
                for text in engine.generate_stream(prepared):
                    parts.append(text)
                    yield _event({"type": "delta", "text": text})
                result = engine.finish(prepared, "".join(parts))
            else:
                # Respuesta sin LLM: un solo trozo (RF-43.4).
                yield _event({"type": "delta", "text": result.response.answer})
            yield _event({"type": "done", "response": result.response.model_dump(mode="json")})
        except Exception as exc:  # noqa: BLE001 - ya se envió el 200: el error va como evento
            logger.warning("La respuesta por partes se cortó: %s", exc)
            failed = True
            yield _event({"type": "error", "message": STREAM_ERROR_MESSAGE})
        finally:
            if failed:
                recorder.record_chat(request.query, "error", [], False, _ms(started), prepared.understood)
            else:
                # Si el visitante se fue a mitad, se registra lo que se estaba respondiendo.
                result = result or engine.finish(prepared, "".join(parts))
                response = result.response
                recorder.record_chat(
                    request.query,
                    result.outcome,
                    [location.id for location in response.locations],
                    response.draw_route,
                    _ms(started),
                    result.understood,
                )

    return StreamingResponse(
        events(),
        media_type="application/x-ndjson",
        # Que ningún proxy junte el flujo antes de entregarlo.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _event(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False) + "\n"
