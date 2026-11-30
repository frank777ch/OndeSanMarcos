-- V14 · Registro anónimo de uso para el panel de estadísticas (HU-41).
--
-- `usage_events`: lo que envía la web (visitas, fichas de lugar, búsquedas, rutas y eventos vistos).
-- `chat_logs`: cada consulta al asistente, registrada por el backend con su resultado.
--
-- Privacidad (RF-41.8): no hay columnas de IP ni de user agent. Los textos se guardan
-- enmascarados (RF-41.30) y a los 90 días se ponen en null; las filas se conservan para
-- que los conteos no cambien (RF-41.10). `simulated` marca los datos de demostración
-- (RF-41.31), que se borran con `python -m app.usage.simulate --clear`.
--
-- `place_id` y `event_id` NO tienen clave foránea a propósito: `deploy.sh restore` hace
-- `truncate places, events … cascade` y con una FK se borraría todo el registro de uso de
-- producción. El backend solo guarda ids que existen al registrar, y las estadísticas hacen
-- join con `places`/`events`, así que un id de un lugar borrado simplemente no aparece.

create table if not exists usage_events (
    id           bigserial primary key,
    kind         text not null check (kind in ('visit', 'place_view', 'search', 'route_request', 'event_view')),
    occurred_at  timestamptz not null default now(),
    session_id   uuid,
    place_id     bigint,
    event_id     bigint,
    origin       text,
    origin_kind  text,
    query        text,
    result_count int,
    simulated    boolean not null default false
);

create index if not exists usage_events_kind_time_idx on usage_events (kind, occurred_at);

create table if not exists chat_logs (
    id          bigserial primary key,
    asked_at    timestamptz not null default now(),
    query       text,
    query_norm  text,
    outcome     text not null check (outcome in ('answered', 'no_info', 'out_of_scope', 'error')),
    place_slugs text[] not null default '{}',
    draw_route  boolean not null default false,
    latency_ms  int not null default 0,
    simulated   boolean not null default false
);

create index if not exists chat_logs_time_idx on chat_logs (asked_at);
