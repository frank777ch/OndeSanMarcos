"""Acceso a Postgres (pgvector) con SQL directo (`psycopg` 3).

Concentra todo lo que el RAG hace con la base: buscar por similitud
(`match_documents`), reemplazar el corpus y subir/borrar fragmentos por lugar.

- El pool de conexiones se abre de forma **perezosa**: el servidor arranca aunque
  la base esté apagada y en modo mock nunca se abre una conexión.
- Cualquier fallo de conexión se convierte en `RagProviderError`, que `main.py`
  devuelve como 503 con un mensaje claro.
- Los vectores viajan como texto (`'[0.1,0.2]'::vector`): no hace falta el
  paquete `pgvector` ni numpy.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool, PoolTimeout

from app.config import Settings
from app.events.timeutil import as_lima
from app.places.text import MAX_SLUG_LENGTH, slugify
from app.rag.errors import RagProviderError
from app.usage import stats as usage_stats
from app.usage.stats import Period

EMPTY_MESSAGE = "La base de conocimiento está vacía; ejecuta ./scripts/dev.sh ingest"
_BATCH = 100
# Clave del bloqueo de aviso (advisory lock) que serializa la creación de lugares.
_PLACE_SLUG_LOCK = 38_0001
_CATEGORY_SLUG_LOCK = 39_0001
_EVENT_SLUG_LOCK = 40_0001

# Columnas de `places` que trae la semilla (el resto tiene valor por defecto).
# Columnas públicas de `places` (sin `created_at` ni `updated_by`): lista explícita
# para que un campo interno nuevo no se filtre por error a la API.
PUBLIC_PLACE_COLUMNS = (
    "id", "slug", "name", "short_name", "category_id", "lat", "lng", "keywords",
    "description", "schedule", "detailed_schedule", "phone", "annex", "email",
    "website", "access_hint", "careers", "services", "usage", "image_url",
    "parent_place_id", "is_published", "updated_at",
)

# Columnas de la semilla: el lugar se identifica por `slug` (el id lo asigna la base) y su
# lugar contenedor se indica por el slug del padre (`parent_slug`).
PLACE_SEED_COLUMNS = (
    "slug", "name", "short_name", "category_slug", "lat", "lng", "keywords",
    "description", "schedule", "detailed_schedule", "phone", "annex", "email",
    "website", "access_hint", "careers", "services", "usage", "image_url",
    "parent_slug",
)


ADMIN_PLACE_COLUMNS = PUBLIC_PLACE_COLUMNS + ("created_at", "updated_by")

# Campos que el administrador puede escribir (HU-30).
EDITABLE_PLACE_COLUMNS = (
    "name", "short_name", "category_id", "lat", "lng", "keywords", "description",
    "schedule", "detailed_schedule", "phone", "annex", "email", "website",
    "access_hint", "careers", "services", "usage", "image_url", "parent_place_id",
    "is_published",
)


# Eventos (V12). Públicas: lo que ve el mapa; administración: más los campos internos.
PUBLIC_EVENT_COLUMNS = (
    "id", "slug", "title", "description", "image_url", "starts_at", "ends_at", "place_id",
    "location_detail", "category", "organizer", "status", "status_note", "is_free", "price_note",
    "audience", "registration_url", "registration_note", "modality", "online_url", "agenda",
    "website", "email", "phone",
)
ADMIN_EVENT_COLUMNS = PUBLIC_EVENT_COLUMNS + ("keywords", "is_published", "created_at", "updated_at", "updated_by")
EDITABLE_EVENT_COLUMNS = (
    "title", "description", "image_url", "starts_at", "ends_at", "place_id", "location_detail",
    "category", "organizer", "status", "status_note", "is_free", "price_note", "audience",
    "registration_url", "registration_note", "modality", "online_url", "agenda", "keywords",
    "website", "email", "phone", "is_published",
)
# Cuándo termina un evento: su `ends_at`, o el fin del día de inicio en hora de Lima si no tiene.
# Debe coincidir con `app.events.timeutil.expires_at`.
_EVENT_ENDS_SQL = (
    "coalesce(ends_at, (date_trunc('day', starts_at at time zone 'America/Lima') + interval '1 day')"
    " at time zone 'America/Lima')"
)


class DuplicateError(Exception):
    """Ya existe una fila con ese id."""


def _admin_columns() -> sql.Composed:
    return sql.SQL(", ").join(sql.Identifier(c) for c in ADMIN_PLACE_COLUMNS)


def event_slug(title: str, starts_at: Any) -> str:
    """Slug de un evento: título + fecha de inicio (`charla-de-ia-2026-11-22`), para distinguir repeticiones."""
    day = as_lima(starts_at).strftime("%Y-%m-%d")
    return f"{slugify(title, 'evento')[: MAX_SLUG_LENGTH - len(day) - 1].strip('-')}-{day}"


def _event_columns(columns: Sequence[str]) -> sql.Composed:
    return sql.SQL(", ").join(sql.Identifier(c) for c in columns)


def _public_columns() -> sql.Composed:
    return sql.SQL(", ").join(sql.Identifier(c) for c in PUBLIC_PLACE_COLUMNS)


def vector_literal(values: Sequence[float]) -> str:
    """Formato de texto que Postgres entiende como `vector`: `[0.1,0.2,...]`."""
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


class Database:
    """Operaciones del RAG sobre la tabla de fragmentos."""

    def __init__(
        self,
        url: str,
        *,
        table: str = "documents",
        match_fn: str = "match_documents",
        timeout: float = 3.0,
    ) -> None:
        self._table = sql.Identifier(table)
        self._match_fn = sql.Identifier(match_fn)
        self._pool = ConnectionPool(
            url,
            min_size=1,
            max_size=5,
            open=False,
            timeout=timeout,
            # Valida la conexión antes de entregarla: si la base se reinició, la
            # conexión vieja se descarta y se abre otra en vez de fallar la consulta.
            check=ConnectionPool.check_connection,
            kwargs={"connect_timeout": max(1, int(timeout)), "row_factory": dict_row},
        )
        self._lock = threading.Lock()
        self._opened = False

    # --- conexión -----------------------------------------------------------

    def _ensure_open(self) -> None:
        with self._lock:
            if not self._opened:
                self._pool.open(wait=False)
                self._opened = True

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection[Any]]:
        """Conexión del pool; los fallos de red salen como `RagProviderError`."""
        self._ensure_open()
        try:
            with self._pool.connection() as conn:
                yield conn
        except (psycopg.OperationalError, PoolTimeout) as exc:
            raise RagProviderError(
                "No se pudo conectar a la base de datos. ¿Está levantada? "
                "Ejecuta ./scripts/dev.sh y revisa DATABASE_URL."
            ) from exc

    def close(self) -> None:
        if self._opened:
            self._pool.close()
            self._opened = False

    # --- lectura ------------------------------------------------------------

    def count(self) -> int:
        with self.connection() as conn:
            row = conn.execute(
                sql.SQL("select count(*) as n from {t}").format(t=self._table)
            ).fetchone()
        return int(row["n"]) if row else 0

    def place_ids(self) -> set[str]:
        """`place_id` distintos presentes en el corpus."""
        with self.connection() as conn:
            rows = conn.execute(
                sql.SQL(
                    "select distinct metadata->>'place_id' as place_id from {t} "
                    "where metadata->>'place_id' is not null and source_type is distinct from 'event'"
                ).format(t=self._table)
            ).fetchall()
        return {row["place_id"] for row in rows}

    def match(self, query_vector: Sequence[float], match_count: int) -> list[dict]:
        """Top `match_count` fragmentos por similitud coseno (`match_documents`).

        Si no hay resultados y la tabla está vacía, lanza `RagProviderError` con
        el mensaje de «base vacía» (RF-23.15).
        """
        query = sql.SQL(
            "select id, content, metadata, similarity from {fn}(%s::vector, %s)"
        ).format(fn=self._match_fn)
        with self.connection() as conn:
            rows = conn.execute(query, (vector_literal(query_vector), match_count)).fetchall()
            if not rows:
                empty = conn.execute(
                    sql.SQL("select not exists (select 1 from {t}) as empty").format(
                        t=self._table
                    )
                ).fetchone()
                if empty and empty["empty"]:
                    raise RagProviderError(EMPTY_MESSAGE)
        return list(rows)

    # --- administradores ----------------------------------------------------

    def admin_exists(self, username: str) -> bool:
        with self.connection() as conn:
            row = conn.execute(
                "select 1 as found from admin_users where username = %s", (username,)
            ).fetchone()
        return row is not None

    def get_admin(self, username: str) -> dict | None:
        """Fila del administrador (`username`, `password_hash`, `created_at`) o `None`."""
        with self.connection() as conn:
            return conn.execute(
                "select username, password_hash, created_at from admin_users where username = %s",
                (username,),
            ).fetchone()

    def update_admin_password(self, username: str, password_hash: str) -> bool:
        """Guarda el nuevo hash (HU-37); `False` si el administrador ya no existe."""
        with self.connection() as conn:
            row = conn.execute(
                "update admin_users set password_hash = %s where username = %s returning id",
                (password_hash, username),
            ).fetchone()
        return row is not None

    def insert_admin(self, username: str, password_hash: str) -> bool:
        """Inserta el administrador; `False` si ya existía (sin error ni cambios)."""
        with self.connection() as conn:
            row = conn.execute(
                "insert into admin_users (username, password_hash) values (%s, %s) "
                "on conflict (username) do nothing returning id",
                (username, password_hash),
            ).fetchone()
        return row is not None

    # --- lugares ------------------------------------------------------------

    def list_place_categories(self) -> list[dict]:
        """Categorías ordenadas por `sort_order` (una consulta)."""
        with self.connection() as conn:
            return list(
                conn.execute(
                    "select id, slug, label, color, icon from place_categories order by sort_order, id"
                ).fetchall()
            )

    def list_places(self, category_id: int | None = None) -> list[dict]:
        """Lugares publicados, por nombre; opcionalmente de una categoría (una consulta)."""
        query = sql.SQL(
            "select {cols} from places where is_published "
            "and (%(category)s::bigint is null or category_id = %(category)s) "
            "order by name, id"
        ).format(cols=_public_columns())
        with self.connection() as conn:
            return list(conn.execute(query, {"category": category_id}).fetchall())

    def get_place(self, place_id: int) -> dict | None:
        """Un lugar publicado, o `None` si no existe o está oculto (una consulta)."""
        query = sql.SQL("select {cols} from places where id = %s and is_published").format(
            cols=_public_columns()
        )
        with self.connection() as conn:
            return conn.execute(query, (place_id,)).fetchone()

    def search_places(self, query: str, limit: int = 8) -> list[dict]:
        """Busca lugares publicados por nombre, sigla o palabra clave (HU-36).

        Ignora tildes y mayúsculas y tolera errores de escritura (`pg_trgm`).
        Orden: (0) sigla o palabra clave exacta, (1) el nombre empieza con el texto,
        (2) el nombre lo contiene, (3) una palabra clave lo contiene, (4) parecido;
        dentro de un nivel, por parecido descendente y luego por nombre.
        """
        sql_text = sql.SQL(
            """
            with q as (select lower(immutable_unaccent(%(q)s)) as t),
            cand as (
                select p.*,
                       lower(immutable_unaccent(p.name)) as n_,
                       lower(immutable_unaccent(coalesce(p.short_name, ''))) as s_,
                       coalesce(
                           (select array_agg(lower(immutable_unaccent(k))) from unnest(p.keywords) k),
                           '{{}}'::text[]
                       ) as k_
                from places p
                where p.is_published
            ),
            ranked as (
                select c.*,
                       case
                           when c.s_ = q.t or q.t = any(c.k_) then 0
                           when starts_with(c.n_, q.t) then 1
                           when position(q.t in c.n_) > 0 then 2
                           when position(q.t in c.s_) > 0
                                or exists (select 1 from unnest(c.k_) k where position(q.t in k) > 0) then 3
                           when length(q.t) >= 3 and (
                                word_similarity(q.t, c.n_) >= 0.3
                                or similarity(q.t, c.s_) >= 0.3
                                or exists (select 1 from unnest(c.k_) k where similarity(q.t, k) >= 0.3)
                           ) then 4
                       end as level_,
                       greatest(
                           word_similarity(q.t, c.n_),
                           similarity(q.t, c.s_),
                           coalesce((select max(similarity(q.t, k)) from unnest(c.k_) k), 0)
                       ) as score_
                from cand c cross join q
            )
            select {cols} from ranked
            where level_ is not null
            order by level_, score_ desc, name, id
            limit %(limit)s
            """
        ).format(cols=_public_columns())
        with self.connection() as conn:
            return list(conn.execute(sql_text, {"q": query, "limit": limit}).fetchall())

    # --- administración de lugares (HU-30) ------------------------------------

    def admin_list_places(
        self,
        category_id: int | None = None,
        published: bool | None = None,
    ) -> list[dict]:
        """Todos los lugares (publicados o no), con campos internos, por nombre."""
        query = sql.SQL(
            "select {cols} from places where "
            "(%(category)s::bigint is null or category_id = %(category)s) "
            "and (%(published)s::boolean is null or is_published = %(published)s) "
            "order by name, id"
        ).format(cols=_admin_columns())
        params = {"category": category_id, "published": published}
        with self.connection() as conn:
            return list(conn.execute(query, params).fetchall())

    def admin_get_place(self, place_id: int) -> dict | None:
        query = sql.SQL("select {cols} from places where id = %s").format(cols=_admin_columns())
        with self.connection() as conn:
            return conn.execute(query, (place_id,)).fetchone()

    _SYNC_PLACE_SELECT = (
        "select p.*, c.label as category_label, parent.name as parent_name "
        "from places p join place_categories c on c.id = p.category_id "
        "left join places parent on parent.id = p.parent_place_id"
    )

    def place_for_sync(self, place_id: int) -> dict | None:
        """Fila de un lugar (publicado o no) con la etiqueta de su categoría y el nombre de su contenedor."""
        with self.connection() as conn:
            return conn.execute(self._SYNC_PLACE_SELECT + " where p.id = %s", (place_id,)).fetchone()

    def places_for_sync(self) -> list[dict]:
        """Todos los lugares (publicados o no) en el formato de `place_for_sync`, por id."""
        with self.connection() as conn:
            return list(conn.execute(self._SYNC_PLACE_SELECT + " order by p.id").fetchall())

    def category_exists(self, category_id: int) -> bool:
        with self.connection() as conn:
            row = conn.execute("select 1 as x from place_categories where id = %s", (category_id,)).fetchone()
        return row is not None

    def place_exists(self, place_id: int) -> bool:
        with self.connection() as conn:
            return conn.execute("select 1 as x from places where id = %s", (place_id,)).fetchone() is not None

    def would_create_cycle(self, place_id: int, parent_id: int) -> bool:
        """Si poner `parent_id` como contenedor de `place_id` formaría un ciclo."""
        with self.connection() as conn:
            row = conn.execute(
                "with recursive up(id, parent) as ("
                "  select id, parent_place_id from places where id = %(parent)s"
                "  union"
                "  select p.id, p.parent_place_id from places p join up on p.id = up.parent"
                ") select exists(select 1 from up where id = %(place)s) as cycle",
                {"parent": parent_id, "place": place_id},
            ).fetchone()
        return bool(row and row["cycle"])

    def create_place(self, data: dict, username: str) -> dict:
        """Crea un lugar (el id lo asigna la base; el slug sale del nombre) y devuelve la fila completa."""
        cols = EDITABLE_PLACE_COLUMNS
        query = sql.SQL(
            "insert into places (slug, {cols}, updated_by) "
            "values (%(slug)s, {marks}, %(user)s) returning {out}"
        ).format(
            cols=sql.SQL(", ").join(sql.Identifier(c) for c in cols),
            marks=sql.SQL(", ").join(sql.Placeholder(c) for c in cols),
            out=_admin_columns(),
        )
        with self.connection() as conn, conn.transaction():
            # Un solo creador a la vez: sin esto, dos altas simultáneas con el mismo nombre elegirían el mismo slug.
            conn.execute("select pg_advisory_xact_lock(%s)", (_PLACE_SLUG_LOCK,))
            params = {
                **{c: data.get(c) for c in cols},
                "user": username,
                "slug": self._free_slug(conn, slugify(data["name"])),
            }
            return conn.execute(query, params).fetchone()  # type: ignore[return-value]

    @staticmethod
    def _free_slug(conn: psycopg.Connection[Any], base: str, table: str = "places") -> str:
        """`base`, o `base-2`, `base-3`… si ya hay una fila con ese slug (la restricción única lo respalda)."""
        taken = {
            row["slug"]
            for row in conn.execute(
                sql.SQL("select slug from {t} where slug = %s or slug like %s").format(t=sql.Identifier(table)),
                (base, f"{base}-%"),
            ).fetchall()
        }
        if base not in taken:
            return base
        n = 2
        while f"{base}-{n}"[:MAX_SLUG_LENGTH] in taken:
            n += 1
        return f"{base}-{n}"[:MAX_SLUG_LENGTH]

    def update_place(self, place_id: int, data: dict, username: str) -> dict | None:
        """Reemplaza los campos editables; `None` si el lugar no existe."""
        cols = EDITABLE_PLACE_COLUMNS
        query = sql.SQL(
            "update places set {sets}, "
            "updated_at = now(), updated_by = %(user)s where id = %(id)s returning {out}"
        ).format(
            sets=sql.SQL(", ").join(
                sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder(c)) for c in cols
            ),
            out=_admin_columns(),
        )
        params = {**{c: data.get(c) for c in cols}, "user": username, "id": place_id}
        with self.connection() as conn:
            return conn.execute(query, params).fetchone()

    def delete_place(self, place_id: int) -> tuple[str, str | int]:
        """`("deleted", slug)`, `("not_found", 0)`, `("has_children", n)` si otros lugares lo contienen
        o `("has_events", n)` si hay eventos que ocurren en él."""
        with self.connection() as conn, conn.transaction():
            row = conn.execute("select slug from places where id = %s for update", (place_id,)).fetchone()
            if row is None:
                return ("not_found", 0)
            n = conn.execute(
                "select count(*)::int as n from places where parent_place_id = %s", (place_id,)
            ).fetchone()["n"]  # type: ignore[index]
            if n:
                return ("has_children", n)
            events = conn.execute(
                "select count(*)::int as n from events where place_id = %s", (place_id,)
            ).fetchone()["n"]  # type: ignore[index]
            if events:
                return ("has_events", events)
            conn.execute("delete from places where id = %s", (place_id,))
            return ("deleted", row["slug"])

    # --- eventos (V12) --------------------------------------------------------

    def upcoming_events(self) -> list[dict]:
        """Eventos que ve el público: publicados, no cancelados y que aún no terminaron, por fecha."""
        query = sql.SQL(
            "select {cols} from events where is_published and status <> 'cancelled' "
            "and " + _EVENT_ENDS_SQL + " > now() order by starts_at, id"
        ).format(cols=_event_columns(PUBLIC_EVENT_COLUMNS))
        with self.connection() as conn:
            return list(conn.execute(query).fetchall())

    def admin_list_events(self, place_id: int | None = None, published: bool | None = None) -> list[dict]:
        """Todos los eventos (publicados o no, pasados o futuros), el más reciente primero."""
        query = sql.SQL(
            "select {cols} from events where "
            "(%(place)s::bigint is null or place_id = %(place)s) "
            "and (%(published)s::boolean is null or is_published = %(published)s) "
            "order by starts_at desc, id desc"
        ).format(cols=_event_columns(ADMIN_EVENT_COLUMNS))
        with self.connection() as conn:
            return list(conn.execute(query, {"place": place_id, "published": published}).fetchall())

    def admin_get_event(self, event_id: int) -> dict | None:
        query = sql.SQL("select {cols} from events where id = %s").format(cols=_event_columns(ADMIN_EVENT_COLUMNS))
        with self.connection() as conn:
            return conn.execute(query, (event_id,)).fetchone()

    def event_exists(self, event_id: int) -> bool:
        with self.connection() as conn:
            return conn.execute("select 1 as x from events where id = %s", (event_id,)).fetchone() is not None

    _SYNC_EVENT_SELECT = (
        "select e.*, p.name as place_name, p.slug as place_slug, parent.name as parent_name "
        "from events e left join places p on p.id = e.place_id "
        "left join places parent on parent.id = p.parent_place_id"
    )

    def event_for_sync(self, event_id: int) -> dict | None:
        """Fila de un evento (publicado o no) con el nombre y slug de su lugar y el nombre de su contenedor."""
        with self.connection() as conn:
            return conn.execute(self._SYNC_EVENT_SELECT + " where e.id = %s", (event_id,)).fetchone()

    def events_for_sync(self) -> list[dict]:
        """Todos los eventos en el formato de `event_for_sync`, por id."""
        with self.connection() as conn:
            return list(conn.execute(self._SYNC_EVENT_SELECT + " order by e.id").fetchall())

    def create_event(self, data: dict, username: str) -> dict:
        """Crea un evento (el id lo asigna la base; el slug sale del título y la fecha) y devuelve la fila."""
        cols = EDITABLE_EVENT_COLUMNS
        query = sql.SQL(
            "insert into events (slug, {cols}, updated_by) values (%(slug)s, {marks}, %(user)s) returning {out}"
        ).format(
            cols=sql.SQL(", ").join(sql.Identifier(c) for c in cols),
            marks=sql.SQL(", ").join(sql.Placeholder(c) for c in cols),
            out=_event_columns(ADMIN_EVENT_COLUMNS),
        )
        with self.connection() as conn, conn.transaction():
            conn.execute("select pg_advisory_xact_lock(%s)", (_EVENT_SLUG_LOCK,))
            params = {
                **{c: data.get(c) for c in cols},
                "user": username,
                "slug": self._free_slug(conn, event_slug(data["title"], data["starts_at"]), "events"),
            }
            return conn.execute(query, params).fetchone()  # type: ignore[return-value]

    def update_event(self, event_id: int, data: dict, username: str) -> dict | None:
        """Reemplaza los campos editables; `None` si el evento no existe. El slug no cambia."""
        cols = EDITABLE_EVENT_COLUMNS
        query = sql.SQL(
            "update events set {sets}, updated_at = now(), updated_by = %(user)s where id = %(id)s returning {out}"
        ).format(
            sets=sql.SQL(", ").join(
                sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder(c)) for c in cols
            ),
            out=_event_columns(ADMIN_EVENT_COLUMNS),
        )
        params = {**{c: data.get(c) for c in cols}, "user": username, "id": event_id}
        with self.connection() as conn:
            return conn.execute(query, params).fetchone()

    def delete_event(self, event_id: int) -> tuple[str, str | int]:
        """`("deleted", slug)` o `("not_found", 0)`."""
        with self.connection() as conn, conn.transaction():
            row = conn.execute("delete from events where id = %s returning slug", (event_id,)).fetchone()
        return ("not_found", 0) if row is None else ("deleted", row["slug"])

    def admin_list_categories(self) -> list[dict]:
        with self.connection() as conn:
            return list(
                conn.execute(
                    "select c.id, c.slug, c.label, c.color, c.icon, c.sort_order, count(p.id)::int as places_count "
                    "from place_categories c left join places p on p.category_id = c.id "
                    "group by c.id order by c.sort_order, c.id"
                ).fetchall()
            )

    def _category_row(self, conn: psycopg.Connection[Any], category_id: int) -> dict:
        return conn.execute(  # type: ignore[return-value]
            "select c.id, c.slug, c.label, c.color, c.icon, c.sort_order, count(p.id)::int as places_count "
            "from place_categories c left join places p on p.category_id = c.id "
            "where c.id = %s group by c.id",
            (category_id,),
        ).fetchone()

    def create_category(self, label: str, color: str, icon: str, sort_order: int | None) -> dict:
        """Crea una categoría: el id lo asigna la base y el slug sale de la etiqueta."""
        with self.connection() as conn, conn.transaction():
            conn.execute("select pg_advisory_xact_lock(%s)", (_CATEGORY_SLUG_LOCK,))
            base = slugify(label, "categoria")
            taken = {
                row["slug"]
                for row in conn.execute(
                    "select slug from place_categories where slug = %s or slug like %s", (base, f"{base}-%")
                ).fetchall()
            }
            slug, n = base, 2
            while slug in taken:
                slug = f"{base}-{n}"[:MAX_SLUG_LENGTH]
                n += 1
            row = conn.execute(
                "insert into place_categories (slug, label, color, icon, sort_order) values "
                "(%s, %s, %s, %s, coalesce(%s, (select coalesce(max(sort_order) + 1, 0) from place_categories))) "
                "returning id",
                (slug, label, color, icon, sort_order),
            ).fetchone()
            return self._category_row(conn, row["id"])  # type: ignore[index]

    def update_category(
        self, category_id: int, label: str, color: str, icon: str, sort_order: int | None
    ) -> dict | None:
        with self.connection() as conn:
            row = conn.execute(
                "update place_categories set label = %s, color = %s, icon = %s, sort_order = coalesce(%s, sort_order) "
                "where id = %s returning id",
                (label, color, icon, sort_order, category_id),
            ).fetchone()
            return None if row is None else self._category_row(conn, category_id)

    def delete_category(self, category_id: int) -> tuple[str, int]:
        """`("deleted"|"not_found"|"in_use", n)`; `n` = lugares que la usan."""
        with self.connection() as conn:
            with conn.transaction():
                exists = conn.execute(
                    "select 1 as x from place_categories where id = %s for update", (category_id,)
                ).fetchone()
                if exists is None:
                    return ("not_found", 0)
                n = conn.execute(
                    "select count(*)::int as n from places where category_id = %s", (category_id,)
                ).fetchone()["n"]  # type: ignore[index]
                if n:
                    return ("in_use", n)
                conn.execute("delete from place_categories where id = %s", (category_id,))
                return ("deleted", 0)

    def insert_place_categories(self, rows: list[dict]) -> int:
        """Inserta las categorías que faltan; devuelve cuántas entraron.

        `on conflict do nothing`: una categoría que ya existe no se modifica.
        """
        with self.connection() as conn:
            with conn.transaction():
                return self._insert_missing(
                    conn,
                    "place_categories",
                    ("slug", "label", "color", "icon", "sort_order"),
                    rows,
                )

    def insert_places(self, rows: list[dict]) -> int:
        """Inserta los lugares que faltan; devuelve cuántos entraron.

        Un lugar cuyo slug ya existe conserva sus datos (las ediciones hechas después de la
        carga no se pisan). Los padres deben venir antes que sus hijos. Se usa `where not exists`
        y no `on conflict`: así una segunda corrida no consume ids de la secuencia.
        """
        cols = [c for c in PLACE_SEED_COLUMNS if c not in ("parent_slug", "category_slug")]
        query = sql.SQL(
            "insert into places ({cols}, category_id, parent_place_id) "
            "select {marks}, (select id from place_categories where slug = %s), "
            "(select id from places where slug = %s) "
            "where not exists (select 1 from places where slug = %s)"
        ).format(
            cols=sql.SQL(", ").join(sql.Identifier(c) for c in cols),
            marks=sql.SQL(", ").join(sql.Placeholder() for _ in cols),
        )
        inserted = 0
        with self.connection() as conn:
            with conn.transaction(), conn.cursor() as cur:
                for row in rows:
                    cur.execute(query, [row[c] for c in cols] + [row["category_slug"], row["parent_slug"], row["slug"]])
                    inserted += cur.rowcount
        return inserted

    @staticmethod
    def _insert_missing(
        conn: psycopg.Connection[Any],
        table: str,
        columns: Sequence[str],
        rows: list[dict],
    ) -> int:
        query = sql.SQL(
            "insert into {t} ({cols}) values ({marks}) on conflict (slug) do nothing"
        ).format(
            t=sql.Identifier(table),
            cols=sql.SQL(", ").join(sql.Identifier(c) for c in columns),
            marks=sql.SQL(", ").join(sql.Placeholder() for _ in columns),
        )
        inserted = 0
        with conn.cursor() as cur:
            for row in rows:
                cur.execute(query, [row[c] for c in columns])
                inserted += cur.rowcount
        return inserted

    # --- escritura ----------------------------------------------------------

    def _insert(self, conn: psycopg.Connection[Any], rows: list[dict]) -> None:
        query = sql.SQL(
            "insert into {t} (content, metadata, embedding, source_type, source_id) "
            "values (%s, %s, %s::vector, %s, %s)"
        ).format(t=self._table)
        for start in range(0, len(rows), _BATCH):
            batch = rows[start : start + _BATCH]
            with conn.cursor() as cur:
                cur.executemany(
                    query,
                    [
                        (
                            r["content"],
                            Jsonb(r["metadata"]),
                            vector_literal(r["embedding"]),
                            r.get("source_type"),
                            r.get("source_id"),
                        )
                        for r in batch
                    ],
                )

    def replace_all(self, rows: list[dict]) -> None:
        """Reemplaza todo el contenido en UNA transacción (atómico e idempotente)."""
        with self.connection() as conn:
            with conn.transaction():
                conn.execute(sql.SQL("delete from {t}").format(t=self._table))
                self._insert(conn, rows)

    def count_place(self, place_id: str) -> int:
        """Fragmentos de un lugar en el corpus, sin contar su ficha (`source_type = 'place'`)."""
        with self.connection() as conn:
            row = conn.execute(
                sql.SQL(
                    "select count(*) as n from {t} where metadata->>'place_id' = %s "
                    "and source_type is distinct from 'place'"
                ).format(t=self._table),
                (place_id,),
            ).fetchone()
        return int(row["n"]) if row else 0

    def replace_place(self, place_id: str, rows: list[dict]) -> None:
        """Borra los fragmentos del lugar e inserta los nuevos, en una transacción.

        No toca la ficha del lugar (`source_type = 'place'`): esa se reemplaza con `replace_source`.
        """
        with self.connection() as conn:
            with conn.transaction():
                conn.execute(
                    sql.SQL(
                        "delete from {t} where metadata->>'place_id' = %s "
                        "and source_type is distinct from 'place'"
                    ).format(t=self._table),
                    (place_id,),
                )
                self._insert(conn, rows)

    def replace_source(self, source_type: str, source_id: str, rows: list[dict]) -> None:
        """Reemplaza los fragmentos de un origen (p. ej. la ficha de un lugar), en una transacción."""
        with self.connection() as conn:
            with conn.transaction():
                self._delete_source(conn, source_type, source_id)
                self._insert(conn, rows)

    def delete_source(self, source_type: str, source_id: str) -> int:
        """Borra los fragmentos de un origen; devuelve cuántos había."""
        with self.connection() as conn:
            with conn.transaction():
                return self._delete_source(conn, source_type, source_id)

    def _delete_source(self, conn: psycopg.Connection[Any], source_type: str, source_id: str) -> int:
        cur = conn.execute(
            sql.SQL("delete from {t} where source_type = %s and source_id = %s").format(t=self._table),
            (source_type, source_id),
        )
        return cur.rowcount

    def insert_rows(self, rows: list[dict]) -> None:
        with self.connection() as conn:
            with conn.transaction():
                self._insert(conn, rows)


    # --- uso (V14, HU-41) -------------------------------------------------------

    def insert_usage_events(self, session_id: str | None, events: Sequence[dict]) -> None:
        """Guarda eventos de la web. Un lugar o evento que ya no existe se guarda como null."""
        if not events:
            return
        query = (
            "insert into usage_events (kind, session_id, place_id, event_id, origin, origin_kind, query, result_count) "
            "values (%(kind)s, %(session_id)s, "
            "(select id from places where id = %(place_id)s), (select id from events where id = %(event_id)s), "
            "%(origin)s, %(origin_kind)s, %(query)s, %(result_count)s)"
        )
        fields = ("place_id", "event_id", "origin", "origin_kind", "query", "result_count")
        rows = [{"kind": e["kind"], "session_id": session_id, **{f: e.get(f) for f in fields}} for e in events]
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.executemany(query, rows)

    def insert_chat_log(self, row: dict) -> None:
        with self.connection() as conn:
            conn.execute(
                "insert into chat_logs (query, query_norm, understood_query, outcome, place_slugs, draw_route, latency_ms) "
                "values (%(query)s, %(query_norm)s, %(understood_query)s, %(outcome)s, %(place_slugs)s, "
                "%(draw_route)s, %(latency_ms)s)",
                row,
            )

    def purge_usage_texts(self, days: int) -> int:
        """Pone en null los textos de más de `days` días; devuelve cuántas filas cambiaron (RF-41.10)."""
        with self.connection() as conn:
            with conn.transaction():
                a = conn.execute(
                    "update chat_logs set query = null, query_norm = null, understood_query = null "
                    "where query is not null and asked_at < now() - make_interval(days => %s)",
                    (days,),
                ).rowcount
                b = conn.execute(
                    "update usage_events set query = null "
                    "where query is not null and occurred_at < now() - make_interval(days => %s)",
                    (days,),
                ).rowcount
        return (a or 0) + (b or 0)

    def usage_summary(self, period: Period) -> dict:
        with self.connection() as conn:
            return usage_stats.summary(conn, period)

    def usage_activity(self, period: Period) -> dict:
        with self.connection() as conn:
            return usage_stats.activity(conn, period)

    def usage_rankings(self, period: Period) -> dict:
        with self.connection() as conn:
            return usage_stats.rankings(conn, period)

    def usage_gaps(self, period: Period) -> dict:
        with self.connection() as conn:
            return usage_stats.gaps(conn, period)

@lru_cache
def _database_for(url: str, table: str, match_fn: str, timeout: float) -> Database:
    return Database(url, table=table, match_fn=match_fn, timeout=timeout)


def get_database(settings: Settings) -> Database:
    """Base compartida para la configuración dada (un solo pool por proceso)."""
    if not settings.database_url:
        raise RagProviderError("Falta DATABASE_URL para usar la base de datos del RAG.")
    return _database_for(
        settings.database_url,
        settings.pgvector_table,
        settings.pgvector_match_fn,
        float(settings.db_connect_timeout),
    )
