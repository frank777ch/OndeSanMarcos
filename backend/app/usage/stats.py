"""Métricas del panel de estadísticas, calculadas con SQL sobre el registro de uso (HU-41).

Las fechas del rango son días de Lima (`from` y `to` incluidos). Todo se agrupa en hora de Lima.
Cada función recibe una conexión de `psycopg` con `dict_row`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from app.events.timeutil import LIMA

TOP = 10
GAPS_LIMIT = 20
_TZ = "America/Lima"

# Visitas: una por pestaña (`session_id`); un evento sin sesión cuenta solo (RF-41.5).
_VISIT_KEY = "coalesce(session_id::text, 'e' || id::text)"


@dataclass(frozen=True)
class Period:
    first: date
    last: date

    @property
    def start(self) -> datetime:
        return datetime.combine(self.first, time.min, tzinfo=LIMA)

    @property
    def end(self) -> datetime:
        return datetime.combine(self.last + timedelta(days=1), time.min, tzinfo=LIMA)

    @property
    def days(self) -> int:
        return (self.last - self.first).days + 1

    def previous(self) -> Period:
        """Periodo de igual duración justo antes de este."""
        last = self.first - timedelta(days=1)
        return Period(last - timedelta(days=self.days - 1), last)

    def params(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end, "first": self.first, "last": self.last}

    def as_range(self) -> dict[str, date]:
        return {"from": self.first, "to": self.last}


def _pct(part: float, total: float) -> float:
    return round(part * 100.0 / total, 1) if total else 0.0


# --- resumen --------------------------------------------------------------------


def _totals(conn: Any, period: Period) -> dict[str, float]:
    events = conn.execute(
        f"""
        select
          count(distinct {_VISIT_KEY}) filter (where kind = 'visit') as visits,
          count(*) filter (where kind = 'place_view') as place_views,
          count(*) filter (where kind = 'route_request') as web_routes,
          count(*) filter (where kind = 'search') as searches,
          count(*) filter (where kind = 'search' and result_count = 0) as empty_searches
        from usage_events
        where occurred_at >= %(start)s and occurred_at < %(end)s
        """,
        period.params(),
    ).fetchone()
    chats = conn.execute(
        """
        select
          count(*) as queries,
          count(*) filter (where outcome = 'no_info') as no_info,
          count(*) filter (where outcome = 'out_of_scope') as out_of_scope,
          count(*) filter (where outcome = 'error') as error,
          count(*) filter (where draw_route) as chat_routes
        from chat_logs
        where asked_at >= %(start)s and asked_at < %(end)s
        """,
        period.params(),
    ).fetchone()
    unanswered = chats["no_info"] + chats["out_of_scope"] + chats["error"]
    return {
        "visits": events["visits"],
        "queries": chats["queries"],
        "unanswered_pct": _pct(unanswered, chats["queries"]),
        "routes": events["web_routes"] + chats["chat_routes"],
        "place_views": events["place_views"],
        "searches_without_results_pct": _pct(events["empty_searches"], events["searches"]),
        "no_info": chats["no_info"],
        "out_of_scope": chats["out_of_scope"],
        "error": chats["error"],
    }


def summary(conn: Any, period: Period) -> dict:
    """KPIs del periodo frente al anterior (RF-41.13)."""
    now = _totals(conn, period)
    before = _totals(conn, period.previous())
    kpis = ("visits", "queries", "unanswered_pct", "routes", "place_views", "searches_without_results_pct")
    return {
        "range": period.as_range(),
        **{k: {"value": now[k], "previous": before[k]} for k in kpis},
        "unanswered": {k: int(now[k]) for k in ("no_info", "out_of_scope", "error")},
    }


# --- actividad ------------------------------------------------------------------


def activity(conn: Any, period: Period) -> dict:
    """Serie diaria con los días en cero (RF-41.14) y matrices día × hora (RF-41.15)."""
    daily = conn.execute(
        f"""
        with days as (
          select generate_series(%(first)s::date, %(last)s::date, interval '1 day')::date as d
        ),
        v as (
          select (occurred_at at time zone '{_TZ}')::date as d, count(distinct {_VISIT_KEY}) as n
          from usage_events
          where kind = 'visit' and occurred_at >= %(start)s and occurred_at < %(end)s
          group by 1
        ),
        q as (
          select (asked_at at time zone '{_TZ}')::date as d, count(*) as n,
                 count(*) filter (where draw_route) as routes
          from chat_logs
          where asked_at >= %(start)s and asked_at < %(end)s
          group by 1
        ),
        r as (
          select (occurred_at at time zone '{_TZ}')::date as d, count(*) as n
          from usage_events
          where kind = 'route_request' and occurred_at >= %(start)s and occurred_at < %(end)s
          group by 1
        )
        select days.d as date,
               coalesce(v.n, 0) as visits,
               coalesce(q.n, 0) as queries,
               coalesce(r.n, 0) + coalesce(q.routes, 0) as routes
        from days
        left join v on v.d = days.d
        left join q on q.d = days.d
        left join r on r.d = days.d
        order by days.d
        """,
        period.params(),
    ).fetchall()

    def heatmap(query: str) -> list[list[int]]:
        grid = [[0] * 24 for _ in range(7)]
        for row in conn.execute(query, period.params()).fetchall():
            grid[int(row["dow"]) - 1][int(row["hour"])] = int(row["n"])
        return grid

    visits = heatmap(
        f"""
        select extract(isodow from occurred_at at time zone '{_TZ}') as dow,
               extract(hour from occurred_at at time zone '{_TZ}') as hour,
               count(distinct {_VISIT_KEY}) as n
        from usage_events
        where kind = 'visit' and occurred_at >= %(start)s and occurred_at < %(end)s
        group by 1, 2
        """
    )
    queries = heatmap(
        f"""
        select extract(isodow from asked_at at time zone '{_TZ}') as dow,
               extract(hour from asked_at at time zone '{_TZ}') as hour,
               count(*) as n
        from chat_logs
        where asked_at >= %(start)s and asked_at < %(end)s
        group by 1, 2
        """
    )
    return {
        "range": period.as_range(),
        "daily": [dict(r) for r in daily],
        "heatmap_visits": visits,
        "heatmap_queries": queries,
    }


# --- rankings -------------------------------------------------------------------


def _top(counts: dict[int, dict], limit: int = TOP) -> list[dict]:
    return sorted(counts.values(), key=lambda c: (-c["count"], c["name"]))[:limit]


def _add(counts: dict[int, dict], place_id: int, name: str, n: int, **breakdowns: str | None) -> None:
    item = counts.setdefault(place_id, {"place_id": place_id, "name": name, "count": 0, "by_origin": {}, "by_origin_kind": {}})
    item["count"] += n
    for field, key in breakdowns.items():
        if key:
            item[field][key] = item[field].get(key, 0) + n


def rankings(conn: Any, period: Period) -> dict:
    """Lugares vistos, destinos de ruta, lugares del asistente y eventos (RF-41.16–41.19)."""
    params = period.params()

    viewed: dict[int, dict] = {}
    for row in conn.execute(
        """
        select p.id, p.name, u.origin, count(*) as n
        from usage_events u join places p on p.id = u.place_id
        where u.kind = 'place_view' and u.occurred_at >= %(start)s and u.occurred_at < %(end)s
        group by p.id, p.name, u.origin
        """,
        params,
    ).fetchall():
        _add(viewed, row["id"], row["name"], row["n"], by_origin=row["origin"])

    routes: dict[int, dict] = {}
    for row in conn.execute(
        """
        select p.id, p.name, u.origin, u.origin_kind, count(*) as n
        from usage_events u join places p on p.id = u.place_id
        where u.kind = 'route_request' and u.occurred_at >= %(start)s and u.occurred_at < %(end)s
        group by p.id, p.name, u.origin, u.origin_kind
        """,
        params,
    ).fetchall():
        _add(routes, row["id"], row["name"], row["n"], by_origin=row["origin"], by_origin_kind=row["origin_kind"])
    # Rutas del asistente: el destino es el primer lugar de la respuesta.
    for row in conn.execute(
        """
        select p.id, p.name, count(*) as n
        from chat_logs c join places p on p.slug = c.place_slugs[1]
        where c.draw_route and c.asked_at >= %(start)s and c.asked_at < %(end)s
        group by p.id, p.name
        """,
        params,
    ).fetchall():
        _add(routes, row["id"], row["name"], row["n"], by_origin="chat")

    mentioned: dict[int, dict] = {}
    for row in conn.execute(
        """
        select p.id, p.name, count(*) as n
        from chat_logs c cross join lateral unnest(c.place_slugs) as s(slug)
        join places p on p.slug = s.slug
        where c.asked_at >= %(start)s and c.asked_at < %(end)s
        group by p.id, p.name
        """,
        params,
    ).fetchall():
        _add(mentioned, row["id"], row["name"], row["n"])

    never = conn.execute(
        """
        select p.id as place_id, p.name
        from places p
        where p.is_published and not exists (
          select 1 from chat_logs c
          where p.slug = any(c.place_slugs) and c.asked_at >= %(start)s and c.asked_at < %(end)s
        )
        order by p.name
        """,
        params,
    ).fetchall()

    events = conn.execute(
        """
        select e.id as event_id, e.title, count(*) as count
        from usage_events u join events e on e.id = u.event_id
        where u.kind = 'event_view' and u.occurred_at >= %(start)s and u.occurred_at < %(end)s
        group by e.id, e.title
        order by count desc, e.title
        limit %(top)s
        """,
        {**params, "top": TOP},
    ).fetchall()

    def strip(items: list[dict], keep_kind: bool = False) -> list[dict]:
        return [{k: v for k, v in i.items() if keep_kind or k != "by_origin_kind"} for i in items]

    return {
        "range": period.as_range(),
        "places_viewed": strip(_top(viewed)),
        "route_destinations": strip(_top(routes), keep_kind=True),
        "assistant_places": strip(_top(mentioned)),
        "never_mentioned": [dict(r) for r in never],
        "events_viewed": [dict(r) for r in events],
    }


# --- huecos ---------------------------------------------------------------------


def gaps(conn: Any, period: Period) -> dict:
    """Preguntas sin respuesta y búsquedas sin resultado más frecuentes (RF-41.20).

    Las preguntas se agrupan por el texto original y por cómo se entendieron (HU-42, RF-42.15):
    «¿y a qué hora abre?» sobre la biblioteca y sobre el comedor son huecos distintos.
    """
    params = {**period.params(), "limit": GAPS_LIMIT}
    unanswered = conn.execute(
        """
        select (array_agg(query order by asked_at desc))[1] as query,
               (array_agg(understood_query order by asked_at desc))[1] as understood_query,
               count(*) as count,
               (array_agg(outcome order by asked_at desc))[1] as outcome,
               max(asked_at) as last_at
        from chat_logs
        where outcome <> 'answered' and query_norm is not null and query_norm <> ''
          and asked_at >= %(start)s and asked_at < %(end)s
        group by query_norm, lower(understood_query)
        order by count desc, last_at desc
        limit %(limit)s
        """,
        params,
    ).fetchall()
    searches = conn.execute(
        """
        select query, count(*) as count, max(occurred_at) as last_at
        from usage_events
        where kind = 'search' and result_count = 0 and query is not null and query <> ''
          and occurred_at >= %(start)s and occurred_at < %(end)s
        group by query
        order by count desc, last_at desc
        limit %(limit)s
        """,
        params,
    ).fetchall()
    return {
        "range": period.as_range(),
        "unanswered": [dict(r) for r in unanswered],
        "searches_without_results": [dict(r) for r in searches],
    }
