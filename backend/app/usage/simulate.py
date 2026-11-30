"""Datos de uso simulados para desarrollo y presentaciones (HU-41, RF-41.31 y 41.32).

Llena `usage_events` y `chat_logs` con uso verosímil sobre los lugares y eventos reales de la base:
más actividad de lunes a viernes y en horario de clases, unos lugares mucho más populares que otros
y una parte de preguntas sin respuesta. Todas las filas llevan `simulated = true`.

Uso:
    python -m app.usage.simulate                 # 6 semanas hasta hoy
    python -m app.usage.simulate --weeks 10 --seed 7
    python -m app.usage.simulate --clear         # borra solo los datos simulados

Solo corre con `APP_ENV=development`, salvo con `--allow-production` (RF-41.32): para llenar el panel
en una prueba de despliegue. Esa opción solo la pasa `./scripts/deploy.sh stats-demo`, que pide
confirmación antes. Nunca en una producción con uso real: los datos simulados se mezclarían con él.
"""

from __future__ import annotations

import argparse
import random
import sys
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from app.config import Settings, get_settings
from app.events.timeutil import LIMA
from app.rag.db import Database
from app.usage.privacy import normalize_query

# Peso de cada hora del día (hora de Lima): clases de 8 a 20, casi nada de madrugada.
_HOUR_WEIGHTS = [0, 0, 0, 0, 0, 1, 2, 5, 10, 12, 12, 11, 13, 12, 10, 10, 11, 10, 8, 6, 4, 2, 1, 1]
# Visitas por día de la semana (lunes a domingo).
_DAY_VISITS = [(70, 110), (75, 115), (75, 115), (70, 110), (60, 95), (18, 35), (10, 22)]

UNANSWERED = [
    ("¿cuánto cuesta un taxi a Miraflores?", "out_of_scope"),
    ("receta de ceviche", "out_of_scope"),
    ("¿quién ganó el partido de ayer?", "out_of_scope"),
    ("requisitos de la beca de posgrado", "no_info"),
    ("¿cuándo es la matrícula del ciclo de verano?", "no_info"),
    ("¿dónde saco el carné universitario?", "no_info"),
    ("¿hay wifi en el comedor?", "no_info"),
    ("¿cómo contacto al decanato de medicina?", "no_info"),
    ("horario del bus interno", "no_info"),
    # Preguntas de seguimiento (HU-42): el panel muestra cómo se entendieron.
    ("¿y el de Letras?", "no_info", "horario de la biblioteca de la Facultad de Letras"),
    ("¿y para posgrado?", "no_info", "requisitos de admisión para posgrado"),
    ("¿y los sábados?", "no_info", "horario del Comedor Universitario los sábados"),
]
EMPTY_SEARCHES = ["fotocopiadora", "cajero bcp", "gimnasio", "bibliotca letras", "estacionamiento", "tópico"]
QUESTION_TEMPLATES = ["¿dónde queda {name}?", "horario de {name}", "¿qué hay en {name}?", "teléfono de {name}"]
ROUTE_TEMPLATES = ["¿cómo llego a {name}?", "llévame a {name}"]


class NotAllowedError(RuntimeError):
    """El comando solo corre en desarrollo."""


def ensure_development(settings: Settings, allow_production: bool = False) -> None:
    if settings.app_env != "development" and not allow_production:
        raise NotAllowedError(
            f"Los datos simulados solo se generan con APP_ENV=development (ahora: {settings.app_env!r}). "
            "En una prueba de despliegue usa ./scripts/deploy.sh stats-demo."
        )


def _weighted(rng: random.Random, items: Sequence[Any], weights: Sequence[float]) -> Any:
    return rng.choices(items, weights=weights, k=1)[0]


def generate(
    places: Sequence[dict],
    events: Sequence[dict],
    *,
    weeks: int,
    now: datetime,
    seed: int,
) -> tuple[list[dict], list[dict]]:
    """Filas de `usage_events` y `chat_logs` (sin insertar). `places` lleva `id`, `slug` y `name`."""
    rng = random.Random(seed)
    if not places:
        return [], []
    order = list(places)
    rng.shuffle(order)
    # Popularidad tipo Zipf: el primero es mucho más visto que el último.
    popularity = [1 / (i + 1) ** 0.9 for i in range(len(order))]
    # Algunos lugares nunca los menciona el asistente (no están en el corpus).
    silent = {p["id"] for p in order[-max(1, len(order) // 6):]}
    event_ids = [e["id"] for e in events]

    usage: list[dict] = []
    chats: list[dict] = []
    today = now.astimezone(LIMA).date()
    first = today - timedelta(days=weeks * 7 - 1)
    for offset in range(weeks * 7):
        day = first + timedelta(days=offset)
        low, high = _DAY_VISITS[day.weekday()]
        # Leve tendencia al alza en el periodo.
        visits = int(rng.randint(low, high) * (0.8 + 0.4 * offset / max(1, weeks * 7)))
        for _ in range(visits):
            hour = _weighted(rng, range(24), _HOUR_WEIGHTS)
            at = datetime(day.year, day.month, day.day, hour, rng.randint(0, 59), rng.randint(0, 59), tzinfo=LIMA)
            if at > now:
                continue
            session = str(uuid.UUID(int=rng.getrandbits(128)))

            def tick(minutes: int = 1) -> datetime:
                nonlocal at
                at = at + timedelta(seconds=rng.randint(10, 60 * minutes))
                return at

            usage.append({"kind": "visit", "session_id": session, "occurred_at": at})
            for _ in range(rng.choice([0, 1, 1, 2, 2, 3, 4])):
                place = _weighted(rng, order, popularity)
                if rng.random() < 0.35:
                    found = rng.random() > 0.12
                    query = normalize_query(place["name"][: rng.randint(4, len(place["name"]))]) if found else rng.choice(EMPTY_SEARCHES)
                    usage.append({
                        "kind": "search", "session_id": session, "occurred_at": tick(),
                        "query": query, "result_count": rng.randint(1, 6) if found else 0,
                        "place_id": place["id"] if found else None,
                    })
                    if not found:
                        continue
                    origin = "search"
                else:
                    origin = _weighted(rng, ["map", "chat", "other"], [7, 2, 1])
                usage.append({"kind": "place_view", "session_id": session, "occurred_at": tick(), "place_id": place["id"], "origin": origin})
                if event_ids and rng.random() < 0.15:
                    usage.append({"kind": "event_view", "session_id": session, "occurred_at": tick(), "event_id": rng.choice(event_ids)})
                if rng.random() < 0.25:
                    usage.append({
                        "kind": "route_request", "session_id": session, "occurred_at": tick(2), "place_id": place["id"],
                        "origin": _weighted(rng, ["place_card", "planner", "chat"], [3, 2, 1]),
                        "origin_kind": _weighted(rng, ["my_location", "place"], [3, 2]),
                    })
            for _ in range(rng.choice([0, 0, 0, 1, 1, 2, 3])):
                asked = tick(3)
                if rng.random() < 0.17:
                    query, outcome, *rest = rng.choice(UNANSWERED)
                    understood = rest[0] if rest else None
                    slugs: list[str] = []
                    route = False
                else:
                    place = rng.choice([p for p in order if p["id"] not in silent] or order)
                    route = rng.random() < 0.3
                    template = rng.choice(ROUTE_TEMPLATES if route else QUESTION_TEMPLATES)
                    query, outcome, slugs = template.format(name=place["name"]), "answered", [place["slug"]]
                    understood = None
                chats.append({
                    "asked_at": asked, "query": query, "query_norm": normalize_query(query),
                    "understood_query": understood, "outcome": outcome,
                    "place_slugs": slugs, "draw_route": route,
                    "latency_ms": rng.randint(600, 4200) if outcome == "answered" else rng.randint(40, 900),
                })
    return usage, chats


def insert(db: Database, usage: Sequence[dict], chats: Sequence[dict]) -> None:
    fields = ("kind", "session_id", "occurred_at", "place_id", "event_id", "origin", "origin_kind", "query", "result_count")
    with db.connection() as conn:
        with conn.transaction(), conn.cursor() as cur:
            cur.executemany(
                f"insert into usage_events ({', '.join(fields)}, simulated) "
                f"values ({', '.join('%(' + f + ')s' for f in fields)}, true)",
                [{f: row.get(f) for f in fields} for row in usage],
            )
            cur.executemany(
                "insert into chat_logs (asked_at, query, query_norm, understood_query, outcome, place_slugs, draw_route, "
                "latency_ms, simulated) values (%(asked_at)s, %(query)s, %(query_norm)s, %(understood_query)s, %(outcome)s, "
                "%(place_slugs)s, %(draw_route)s, %(latency_ms)s, true)",
                list(chats),
            )


def clear(db: Database) -> tuple[int, int]:
    """Borra solo los datos simulados; devuelve cuántas filas de cada tabla."""
    with db.connection() as conn:
        with conn.transaction():
            a = conn.execute("delete from usage_events where simulated").rowcount
            b = conn.execute("delete from chat_logs where simulated").rowcount
    return a or 0, b or 0


def load_catalog(db: Database) -> tuple[list[dict], list[dict]]:
    with db.connection() as conn:
        places = list(conn.execute("select id, slug, name from places where is_published order by id").fetchall())
        events = list(conn.execute("select id from events where is_published order by id").fetchall())
    return places, events


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Datos de uso simulados para el panel de estadísticas (desarrollo o prueba de despliegue).")
    parser.add_argument("--weeks", type=int, default=6, help="Semanas hacia atrás desde hoy (por defecto 6).")
    parser.add_argument("--seed", type=int, default=41, help="Semilla para repetir los mismos datos.")
    parser.add_argument("--clear", action="store_true", help="Borra los datos simulados y no genera nuevos.")
    parser.add_argument(
        "--allow-production",
        action="store_true",
        help="Permite correr fuera de desarrollo (prueba de despliegue). Lo usa deploy.sh stats-demo.",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    try:
        ensure_development(settings, args.allow_production)
    except NotAllowedError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if not settings.database_url:
        print("Error: falta DATABASE_URL.", file=sys.stderr)
        return 2
    # Conexión propia (no la compartida de `get_database`): se cierra al terminar sin afectar a nadie.
    db = Database(settings.database_url, timeout=float(settings.db_connect_timeout))
    try:
        return _run(db, args)
    finally:
        db.close()


def _run(db: Database, args: argparse.Namespace) -> int:
    removed = clear(db)
    if args.clear:
        print(f"Datos simulados borrados: {removed[0]} eventos de uso y {removed[1]} consultas.")
        return 0
    if not 1 <= args.weeks <= 52:
        print("Error: --weeks debe estar entre 1 y 52.", file=sys.stderr)
        return 2

    places, events = load_catalog(db)
    if not places:
        print("Error: no hay lugares publicados; ejecuta ./scripts/dev.sh seed-places.", file=sys.stderr)
        return 1
    usage, chats = generate(places, events, weeks=args.weeks, now=datetime.now(LIMA), seed=args.seed)
    insert(db, usage, chats)
    print(f"Datos simulados: {len(usage)} eventos de uso y {len(chats)} consultas en {args.weeks} semanas.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
