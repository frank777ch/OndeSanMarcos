"""Endpoints de estadísticas: sesión, rango y contrato (HU-41). Las métricas se prueban en integración."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.admin_stats import get_stats_store, today_lima
from app.auth.dependencies import get_store
from app.auth.tokens import create_access_token
from app.config import get_settings
from app.main import create_app
from app.rag.errors import RagProviderError
from tests.fake_admin import FakeAdminStore

SECRET = "secreto-de-pruebas-con-mas-de-32-caracteres"
ENDPOINTS = ["summary", "activity", "rankings", "gaps"]


def rng(p):
    return {"from": p.first.isoformat(), "to": p.last.isoformat()}


class FakeStats:
    def __init__(self, fail=False):
        self.periods = []
        self.fail = fail

    def _seen(self, p):
        if self.fail:
            raise RagProviderError("No se pudo conectar a la base de datos.")
        self.periods.append(p)

    def usage_summary(self, p):
        self._seen(p)
        k = {"value": 1, "previous": 0}
        return {"range": rng(p), "visits": k, "queries": k, "unanswered_pct": k, "routes": k, "place_views": k,
                "searches_without_results_pct": k, "unanswered": {"no_info": 0, "out_of_scope": 1, "error": 0}}

    def usage_activity(self, p):
        self._seen(p)
        grid = [[0] * 24 for _ in range(7)]
        return {"range": rng(p), "daily": [], "heatmap_visits": grid, "heatmap_queries": grid}

    def usage_rankings(self, p):
        self._seen(p)
        return {"range": rng(p), "places_viewed": [], "route_destinations": [], "assistant_places": [],
                "never_mentioned": [], "events_viewed": []}

    def usage_gaps(self, p):
        self._seen(p)
        return {"range": rng(p), "unanswered": [], "searches_without_results": []}


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def stats():
    return FakeStats()


@pytest.fixture
def client(stats):
    admins = FakeAdminStore()
    admins.admins["admin"] = "hash"
    app = create_app()
    app.dependency_overrides[get_store] = lambda: admins
    app.dependency_overrides[get_stats_store] = lambda: stats
    c = TestClient(app)
    token, _ = create_access_token("admin", SECRET, 60)
    c.headers["Authorization"] = f"Bearer {token}"
    return c


@pytest.mark.parametrize("name", ENDPOINTS)
def test_rf_41_11_sin_sesion_es_401(client, name):
    assert TestClient(client.app).get(f"/api/admin/stats/{name}").status_code == 401


@pytest.mark.parametrize("name", ENDPOINTS)
def test_rf_41_12_por_defecto_los_ultimos_30_dias(client, stats, name):
    r = client.get(f"/api/admin/stats/{name}")
    assert r.status_code == 200
    p = stats.periods[-1]
    assert p.last == today_lima() and p.days == 30
    assert r.json()["range"] == {"from": p.first.isoformat(), "to": p.last.isoformat()}
    assert r.headers["cache-control"] == "no-store"


def test_rf_41_12_rango_explicito(client, stats):
    client.get("/api/admin/stats/summary", params={"from": "2026-11-01", "to": "2026-11-07"})
    assert (stats.periods[-1].first, stats.periods[-1].last) == (date(2026, 11, 1), date(2026, 11, 7))


@pytest.mark.parametrize(
    "params",
    [{"from": "2026-11-08", "to": "2026-11-01"}, {"from": "2025-01-01", "to": "2026-11-01"}, {"from": "ayer"}],
)
def test_rf_41_12_rango_invalido_es_422(client, params):
    assert client.get("/api/admin/stats/summary", params=params).status_code == 422


def test_rf_41_12_maximo_365_dias(client):
    last = date(2026, 11, 30)
    first = last - timedelta(days=364)
    params = {"from": first.isoformat(), "to": last.isoformat()}
    assert client.get("/api/admin/stats/gaps", params=params).status_code == 200


def test_periodo_anterior_de_igual_duracion(client, stats):
    client.get("/api/admin/stats/summary", params={"from": "2026-11-08", "to": "2026-11-14"})
    prev = stats.periods[-1].previous()
    assert (prev.first, prev.last) == (date(2026, 11, 1), date(2026, 11, 7))


@pytest.mark.parametrize("name", ENDPOINTS)
def test_rf_41_21_base_caida_es_503(client, name):
    client.app.dependency_overrides[get_stats_store] = lambda: FakeStats(fail=True)
    r = client.get(f"/api/admin/stats/{name}")
    assert r.status_code == 503
    assert "base de datos" in r.json()["detail"]


def test_rf_41_21_documentado_en_openapi(client):
    paths = client.get("/openapi.json").json()["paths"]
    for name in ENDPOINTS:
        assert f"/api/admin/stats/{name}" in paths
    assert "/api/usage" in paths
