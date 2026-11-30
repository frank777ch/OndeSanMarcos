"""Registro de uso y estadísticas contra Postgres real (HU-41, V14)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import psycopg
import pytest

from app.events.timeutil import LIMA
from app.usage import simulate
from app.usage.recorder import UsageRecorder
from app.usage.stats import Period

pytestmark = pytest.mark.integration

WEEK = Period(date(2026, 11, 2), date(2026, 11, 8))  # lunes a domingo


def lima(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=LIMA)


@pytest.fixture
def base(db, test_database_url):
    """Dos lugares publicados (biblioteca y comedor), uno oculto y un evento; tablas de uso vacías."""
    with psycopg.connect(test_database_url, autocommit=True) as conn:
        conn.execute("truncate usage_events, chat_logs, events, places, place_categories restart identity cascade")
        cat = conn.execute(
            "insert into place_categories (slug, label, color, icon, sort_order) "
            "values ('servicios', 'Servicios', '#3056ac', 'wrench', 0) returning id"
        ).fetchone()[0]
        ids = {}
        for slug, name, published in [("biblioteca", "Biblioteca Central", True), ("comedor", "Comedor", True), ("oculto", "Oculto", False)]:
            ids[slug] = conn.execute(
                "insert into places (slug, name, category_id, lat, lng, is_published) values (%s, %s, %s, -12.05, -77.08, %s) returning id",
                (slug, name, cat, published),
            ).fetchone()[0]
        ids["feria"] = conn.execute(
            "insert into events (slug, title, starts_at, category, status, modality, place_id) "
            "values ('feria', 'Feria del Libro', now() + interval '2 days', 'feria', 'scheduled', 'in_person', %s) returning id",
            (ids["biblioteca"],),
        ).fetchone()[0]
    return ids


def usage(conn, kind, at, **fields):
    cols = ["kind", "occurred_at", *fields]
    conn.execute(
        f"insert into usage_events ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))})",
        [kind, at, *fields.values()],
    )


def chat(conn, at, query, outcome, slugs=(), route=False, understood=None):
    conn.execute(
        "insert into chat_logs (asked_at, query, query_norm, understood_query, outcome, place_slugs, draw_route, latency_ms) "
        "values (%s, %s, %s, %s, %s, %s, %s, 100)",
        (at, query, query.lower(), understood, outcome, list(slugs), route),
    )


@pytest.fixture
def filled(base, test_database_url):
    b, c, f = base["biblioteca"], base["comedor"], base["feria"]
    s1, s2 = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"
    with psycopg.connect(test_database_url, autocommit=True) as conn:
        # Lunes 2: dos pestañas (una recarga la página: cuenta una vez).
        usage(conn, "visit", lima(2, 9), session_id=s1)
        usage(conn, "visit", lima(2, 9, 5), session_id=s1)
        usage(conn, "visit", lima(2, 23, 30), session_id=s2)  # 23:30 Lima = martes 04:30 UTC
        usage(conn, "place_view", lima(2, 9, 1), place_id=b, origin="search")
        usage(conn, "place_view", lima(2, 9, 2), place_id=b, origin="map")
        usage(conn, "place_view", lima(3, 10), place_id=c, origin="map")
        usage(conn, "search", lima(2, 9), query="biblioteca", result_count=2, place_id=b)
        usage(conn, "search", lima(3, 9), query="fotocopiadora", result_count=0)
        usage(conn, "search", lima(4, 9), query="fotocopiadora", result_count=0)
        usage(conn, "route_request", lima(2, 9, 3), place_id=c, origin="place_card", origin_kind="my_location")
        usage(conn, "event_view", lima(2, 9, 4), event_id=f)
        chat(conn, lima(2, 10), "horario de la biblioteca", "answered", ["biblioteca"])
        chat(conn, lima(3, 10), "¿cómo llego al comedor?", "answered", ["comedor"], route=True)
        # HU-46: la ruta del chat cuenta cuando se inicia en el planificador, no al preguntar.
        usage(conn, "route_request", lima(3, 10, 1), place_id=c, origin="chat", origin_kind="place")
        chat(conn, lima(3, 11), "taxi a miraflores", "out_of_scope")
        chat(conn, lima(4, 11), "Taxi a Miraflores", "out_of_scope")
        chat(conn, lima(5, 11), "beca de posgrado", "no_info")
        # Fuera del rango (semana anterior): solo cuenta como «periodo anterior».
        usage(conn, "visit", lima(1, 12) - timedelta(days=1), session_id=s1)
        chat(conn, lima(1, 12) - timedelta(days=1), "horario de la biblioteca", "answered", ["biblioteca"])
    return base


def test_rf_41_13_resumen_con_periodo_anterior(db, filled):
    s = db.usage_summary(WEEK)
    assert s["visits"] == {"value": 2, "previous": 1}
    assert s["queries"] == {"value": 5, "previous": 1}
    assert s["unanswered_pct"] == {"value": 60.0, "previous": 0.0}
    assert s["unanswered"] == {"no_info": 1, "out_of_scope": 2, "error": 0}
    assert s["routes"]["value"] == 2  # una desde la ficha y una desde el chat (HU-46)
    assert s["place_views"]["value"] == 3
    assert s["searches_without_results_pct"]["value"] == pytest.approx(66.7)


def test_rf_41_14_serie_diaria_con_dias_en_cero(db, filled):
    daily = db.usage_activity(WEEK)["daily"]
    assert [d["date"] for d in daily] == [date(2026, 11, d) for d in range(2, 9)]
    assert daily[0] == {"date": date(2026, 11, 2), "visits": 2, "queries": 1, "routes": 1}
    assert daily[1]["routes"] == 1 and daily[1]["queries"] == 2
    assert daily[6] == {"date": date(2026, 11, 8), "visits": 0, "queries": 0, "routes": 0}


def test_rf_41_15_matriz_en_hora_de_lima(db, filled):
    a = db.usage_activity(WEEK)
    assert len(a["heatmap_visits"]) == 7 and all(len(r) == 24 for r in a["heatmap_visits"])
    assert a["heatmap_visits"][0][9] == 1
    assert a["heatmap_visits"][0][23] == 1  # lunes 23:30 en Lima, no martes en UTC
    assert a["heatmap_queries"][1][10] == 1 and a["heatmap_queries"][1][11] == 1


def test_rf_41_16_a_19_rankings(db, filled):
    r = db.usage_rankings(WEEK)
    b, c = filled["biblioteca"], filled["comedor"]
    assert r["places_viewed"][0] == {"place_id": b, "name": "Biblioteca Central", "count": 2, "by_origin": {"search": 1, "map": 1}}
    assert r["route_destinations"] == [
        {"place_id": c, "name": "Comedor", "count": 2, "by_origin": {"place_card": 1, "chat": 1}, "by_origin_kind": {"my_location": 1, "place": 1}}
    ]
    assert {p["name"]: p["count"] for p in r["assistant_places"]} == {"Biblioteca Central": 1, "Comedor": 1}
    assert r["never_mentioned"] == []  # el lugar oculto no cuenta
    assert r["events_viewed"] == [{"event_id": filled["feria"], "title": "Feria del Libro", "count": 1}]


def test_rf_41_18_nunca_mencionados(db, filled, test_database_url):
    with psycopg.connect(test_database_url, autocommit=True) as conn:
        conn.execute("delete from chat_logs where 'comedor' = any(place_slugs)")
    names = [p["name"] for p in db.usage_rankings(WEEK)["never_mentioned"]]
    assert names == ["Comedor"]


def test_rf_41_20_huecos_agrupados(db, filled):
    g = db.usage_gaps(WEEK)
    first = g["unanswered"][0]
    assert first["count"] == 2 and first["outcome"] == "out_of_scope"
    assert first["query"] == "Taxi a Miraflores"  # el texto más reciente del grupo
    assert [u["query"] for u in g["unanswered"]] == ["Taxi a Miraflores", "beca de posgrado"]
    assert g["searches_without_results"][0]["query"] == "fotocopiadora"
    assert g["searches_without_results"][0]["count"] == 2


def test_rango_vacio_sin_errores(db, base):
    p = Period(date(2020, 1, 1), date(2020, 1, 7))
    assert db.usage_summary(p)["unanswered_pct"] == {"value": 0.0, "previous": 0.0}
    assert len(db.usage_activity(p)["daily"]) == 7
    assert db.usage_rankings(p)["places_viewed"] == []
    assert db.usage_gaps(p)["unanswered"] == []


def test_rf_41_8_sin_columnas_de_ip(test_database_url):
    with psycopg.connect(test_database_url) as conn:
        cols = {r[0] for r in conn.execute(
            "select column_name from information_schema.columns where table_name in ('usage_events', 'chat_logs')"
        )}
    assert not cols & {"ip", "ip_address", "user_agent", "client"}


def test_rf_41_1_registro_real_ignora_lugar_inexistente(db, base):
    rec = UsageRecorder(lambda: db)
    rec.record_events(None, [
        {"kind": "place_view", "place_id": base["biblioteca"], "origin": "map"},
        {"kind": "place_view", "place_id": 99999, "origin": "map"},
    ])
    with db.connection() as conn:
        rows = conn.execute("select place_id from usage_events order by id").fetchall()
    assert [r["place_id"] for r in rows] == [base["biblioteca"], None]


def test_rf_41_10_purga_textos_y_conserva_filas(db, base, test_database_url):
    old = datetime.now(timezone.utc) - timedelta(days=91)
    with psycopg.connect(test_database_url, autocommit=True) as conn:
        chat(conn, old, "pregunta vieja", "no_info")
        chat(conn, datetime.now(timezone.utc), "pregunta nueva", "no_info")
        usage(conn, "search", old, query="vieja", result_count=0)
    assert db.purge_usage_texts(90) == 2
    with db.connection() as conn:
        assert conn.execute("select count(*) as n from chat_logs").fetchone()["n"] == 2
        texts = [r["query"] for r in conn.execute("select query from chat_logs order by asked_at")]
        assert texts == [None, "pregunta nueva"]
        assert conn.execute("select query from usage_events").fetchone()["query"] is None


# --- HU-42: pregunta entendida -------------------------------------------------------------------


def test_rf_42_15_huecos_separados_por_pregunta_entendida(db, base, test_database_url):
    with psycopg.connect(test_database_url, autocommit=True) as conn:
        chat(conn, lima(2, 10), "¿y los sábados?", "no_info", understood="horario de la biblioteca los sábados")
        chat(conn, lima(3, 10), "¿y los sábados?", "no_info", understood="Horario de la biblioteca los sábados")
        chat(conn, lima(4, 10), "¿y los sábados?", "no_info", understood="horario del comedor los sábados")
        chat(conn, lima(5, 10), "beca de posgrado", "no_info")
    gaps = {(u["query"], u["understood_query"]): u["count"] for u in db.usage_gaps(WEEK)["unanswered"]}
    assert gaps == {
        ("¿y los sábados?", "Horario de la biblioteca los sábados"): 2,
        ("¿y los sábados?", "horario del comedor los sábados"): 1,
        ("beca de posgrado", None): 1,
    }


def test_rf_42_14_registro_real_y_purga_de_la_pregunta_entendida(db, base):
    rec = UsageRecorder(lambda: db)
    rec.record_chat("¿y eso?", "no_info", [], False, 10, "trámite del DNI 70123456")
    with db.connection() as conn:
        assert conn.execute("select understood_query from chat_logs").fetchone()["understood_query"] == "trámite del DNI [número]"
        conn.execute("update chat_logs set asked_at = now() - interval '91 days'")
    db.purge_usage_texts(90)
    with db.connection() as conn:
        row = conn.execute("select query, understood_query from chat_logs").fetchone()
    assert row == {"query": None, "understood_query": None}


# --- datos simulados (RF-41.31, 41.32) -------------------------------------------


def test_rf_41_31_simula_y_borra_solo_lo_simulado(db, filled):
    places, events = simulate.load_catalog(db)
    usage_rows, chats = simulate.generate(places, events, weeks=2, now=datetime.now(LIMA), seed=1)
    assert usage_rows and chats
    simulate.insert(db, usage_rows, chats)
    with db.connection() as conn:
        assert conn.execute("select count(*) as n from usage_events where simulated").fetchone()["n"] == len(usage_rows)
    simulate.clear(db)
    with db.connection() as conn:
        assert conn.execute("select count(*) as n from usage_events where simulated").fetchone()["n"] == 0
        assert conn.execute("select count(*) as n from usage_events").fetchone()["n"] > 0  # las reales siguen
        assert conn.execute("select count(*) as n from chat_logs").fetchone()["n"] == 6


def test_rf_41_31_los_datos_llenan_todos_los_bloques(db, base):
    places, events = simulate.load_catalog(db)
    now = datetime(2026, 11, 30, 21, tzinfo=LIMA)
    simulate.insert(db, *simulate.generate(places, events, weeks=4, now=now, seed=3))
    p = Period(date(2026, 11, 1), date(2026, 11, 30))
    assert db.usage_summary(p)["visits"]["value"] > 100
    r = db.usage_rankings(p)
    assert r["places_viewed"] and r["route_destinations"] and r["assistant_places"] and r["events_viewed"]
    g = db.usage_gaps(p)
    assert g["unanswered"] and g["searches_without_results"]


def test_rf_41_32_se_niega_fuera_de_desarrollo(monkeypatch, capsys):
    from app.config import get_settings

    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    try:
        assert simulate.main([]) == 2
        assert "APP_ENV=development" in capsys.readouterr().err
    finally:
        get_settings.cache_clear()


def test_restore_de_lugares_no_borra_el_uso(db, filled, test_database_url):
    """`deploy.sh restore` trunca places y events con cascade: el registro de uso debe sobrevivir."""
    with psycopg.connect(test_database_url, autocommit=True) as conn:
        conn.execute("truncate place_categories, places, events, documents restart identity cascade")
        assert conn.execute("select count(*) from usage_events").fetchone()[0] > 0
        assert conn.execute("select count(*) from chat_logs").fetchone()[0] > 0


def test_rf_41_32_con_allow_production_corre_fuera_de_desarrollo(monkeypatch, base, test_database_url, capsys):
    """La prueba de despliegue (`deploy.sh stats-demo`) pasa `--allow-production`."""
    from app.config import get_settings

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    get_settings.cache_clear()
    try:
        assert simulate.main(["--allow-production", "--weeks", "1"]) == 0
        assert "Datos simulados:" in capsys.readouterr().out
        assert simulate.main(["--allow-production", "--clear"]) == 0
    finally:
        get_settings.cache_clear()
    with psycopg.connect(test_database_url) as conn:
        assert conn.execute("select count(*) from usage_events where simulated").fetchone()[0] == 0

