"""Guarda el uso en la base sin afectar nunca a quien lo origina (RF-41.9).

Los textos se enmascaran antes de guardarse (RF-41.30). Cada cierto tiempo se purgan los textos de
más de 90 días (RF-41.10). Cualquier error se registra en el log y se descarta.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence
from typing import Protocol

from app.usage.privacy import mask_pii, normalize_query

logger = logging.getLogger(__name__)

RETENTION_DAYS = 90
_PURGE_EVERY = 24 * 60 * 60


class UsageStore(Protocol):
    def insert_usage_events(self, session_id: str | None, events: Sequence[dict]) -> None: ...
    def insert_chat_log(self, row: dict) -> None: ...
    def purge_usage_texts(self, days: int) -> int: ...


class UsageRecorder:
    def __init__(self, store_factory: Callable[[], UsageStore], clock: Callable[[], float] = time.monotonic) -> None:
        self._store_factory = store_factory
        self._clock = clock
        self._last_purge: float | None = None
        self._lock = threading.Lock()

    def record_events(self, session_id: str | None, events: Sequence[dict]) -> None:
        """Eventos de la web; los textos de búsqueda se enmascaran y normalizan."""
        try:
            rows = []
            for event in events:
                row = dict(event)
                if row.get("query"):
                    # Se agrupa por texto: se guarda enmascarado y normalizado (RF-41.2, 41.30).
                    row["query"] = normalize_query(mask_pii(row["query"]))
                rows.append(row)
            self._store_factory().insert_usage_events(session_id, rows)
            self._maybe_purge()
        except Exception as exc:  # noqa: BLE001 — el registro nunca debe romper a quien lo llama
            logger.warning("No se pudo registrar el uso de la web: %s", exc)

    def record_chat(
        self,
        query: str,
        outcome: str,
        place_slugs: Sequence[str],
        draw_route: bool,
        latency_ms: int,
        understood: str | None = None,
    ) -> None:
        """Una consulta al asistente con su resultado (RF-41.6) y la pregunta entendida (RF-42.14)."""
        try:
            masked = mask_pii(query)
            query_norm = normalize_query(masked)
            understood_masked = mask_pii(understood) if understood else None
            # Solo si cambia algo más que mayúsculas, tildes o signos.
            if understood_masked is not None and normalize_query(understood_masked) == query_norm:
                understood_masked = None
            self._store_factory().insert_chat_log(
                {
                    "query": masked,
                    "query_norm": query_norm,
                    "understood_query": understood_masked,
                    "outcome": outcome,
                    "place_slugs": list(place_slugs),
                    "draw_route": draw_route,
                    "latency_ms": max(0, int(latency_ms)),
                }
            )
            self._maybe_purge()
        except Exception as exc:  # noqa: BLE001
            logger.warning("No se pudo registrar la consulta al asistente: %s", exc)

    def purge(self) -> None:
        """Pone en null los textos de más de 90 días; las filas se conservan (RF-41.10)."""
        try:
            removed = self._store_factory().purge_usage_texts(RETENTION_DAYS)
            if removed:
                logger.info("Textos de uso purgados: %s", removed)
        except Exception:  # noqa: BLE001
            logger.warning("No se pudieron purgar los textos de uso antiguos", exc_info=True)

    def _maybe_purge(self) -> None:
        with self._lock:
            now = self._clock()
            if self._last_purge is not None and now - self._last_purge < _PURGE_EVERY:
                return
            self._last_purge = now
        self.purge()


def _default_store() -> UsageStore:
    from app.config import get_settings
    from app.rag.db import get_database

    return get_database(get_settings())


_recorder = UsageRecorder(_default_store)


def get_recorder() -> UsageRecorder:
    """Registrador compartido (se reemplaza en los tests)."""
    return _recorder
