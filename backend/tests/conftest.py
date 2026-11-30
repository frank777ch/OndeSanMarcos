"""Configuración de pruebas: fuerza el modo mock (hermético y offline).

Independiza la suite del archivo `.env` local del desarrollador, que puede
apuntar a un LLM real (p. ej. Gemini). Al fijar `RAG_USE_MOCK=true` por variable
de entorno —que tiene prioridad sobre `.env` en pydantic-settings— los tests son
deterministas y no hacen llamadas de red.
"""

import os

os.environ["RAG_USE_MOCK"] = "true"
os.environ["JWT_SECRET"] = "secreto-de-pruebas-con-mas-de-32-caracteres"

from app.config import get_settings  # noqa: E402
from app.places.directory import get_place_directory  # noqa: E402
from app.rag.engine import get_engine  # noqa: E402

# Descarta cualquier configuración/motor cacheado que se hubiera construido
# leyendo el `.env` antes de fijar la variable de entorno.
get_settings.cache_clear()
get_engine.cache_clear()
get_place_directory.cache_clear()


import pytest  # noqa: E402

from app.usage import recorder as _usage_recorder  # noqa: E402


@pytest.fixture(autouse=True)
def _usage_en_memoria(monkeypatch):
    """El registro de uso (HU-41) nunca escribe en la base de desarrollo durante las pruebas."""
    from tests.fake_usage import FakeUsageStore

    store = FakeUsageStore()
    monkeypatch.setattr(_usage_recorder, "_recorder", _usage_recorder.UsageRecorder(lambda: store))
    yield store
