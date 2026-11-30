# HU-41 · Plan técnico

- **Spec:** [spec.md](spec.md)
- **Estado:** Ejecutado

> No repite los requisitos; los cita por ID.

## 1. Enfoque
Dos tablas nuevas en Postgres: una para los eventos que envía la web y otra para las consultas al asistente, que registra el backend. Los textos se enmascaran antes de guardarse. La web junta los eventos en una cola y los envía en lotes a un endpoint público, sin bloquear nada ni mostrar errores. Cuatro endpoints de administrador calculan las métricas con SQL (agrupando en hora de Lima), y la pestaña «Estadísticas» las pinta con SVG propio, sin librerías de gráficos. Un comando de desarrollo llena las tablas con datos simulados.

## 2. Datos y tipos

### Migración `V14__usage_analytics.sql`
```sql
create table usage_events (
  id           bigserial primary key,
  kind         text not null check (kind in ('visit','place_view','search','route_request','event_view')),
  occurred_at  timestamptz not null default now(),
  session_id   uuid,                                   -- id por pestaña (RF-41.5)
  place_id     bigint,      -- place_view y destino de route_request (sin FK: ver Historial)
  event_id     bigint,
  origin       text,       -- place_view: map|search|chat|other · route_request: planner|place_card
  origin_kind  text,       -- route_request: my_location|place
  query        text,       -- search, enmascarado (RF-41.30); null tras 90 días (RF-41.10)
  result_count int,        -- search
  simulated    boolean not null default false           -- RF-41.31
);
create index on usage_events (kind, occurred_at);

create table chat_logs (
  id          bigserial primary key,
  asked_at    timestamptz not null default now(),
  query       text,        -- enmascarado; null tras 90 días
  query_norm  text,        -- sin tildes, minúsculas y sin signos, para agrupar (RF-41.20)
  outcome     text not null check (outcome in ('answered','no_info','out_of_scope','error')),
  place_slugs text[] not null default '{}',  -- el asistente nombra los lugares por slug hasta HU-29
  draw_route  boolean not null default false,
  latency_ms  int not null,
  simulated   boolean not null default false
);
create index on chat_logs (asked_at);
```
- No hay columnas de IP ni de user agent (RF-41.8). La IP solo se usa en memoria para el límite de peticiones y no se guarda.
- Retención (RF-41.10): `update … set query = null, query_norm = null where … < now() - interval '90 days'`. Las filas se quedan para que los conteos se conserven. Se ejecuta al arrancar y como máximo una vez al día desde el registro.

### Contrato del endpoint público
`POST /api/usage` con `{ "session_id": uuid, "events": [ … ] }`, de 1 a 20 eventos. Cada evento es una unión discriminada por `kind` con sus campos y `extra="forbid"` (RF-41.7). Responde 204, 422 si el contenido no es válido y 429 si se supera el límite.

### Respuestas de estadísticas
Todas aceptan `?from=YYYY-MM-DD&to=YYYY-MM-DD` (fechas de Lima, por defecto los últimos 30 días, máximo 365; si no, 422).
- `GET /api/admin/stats/summary` → los KPIs de RF-41.13, cada uno como `{value, previous}`, más el desglose del % sin respuesta.
- `GET /api/admin/stats/activity` → `daily: [{date, visits, queries, routes}]` (con días en cero incluidos, vía `generate_series`) y `heatmap: number[7][24]` para visitas y consultas (RF-41.14, 41.15).
- `GET /api/admin/stats/rankings` → `places_viewed`, `route_destinations`, `assistant_places`, `never_mentioned` y `events_viewed` (RF-41.16 a 41.19).
- `GET /api/admin/stats/gaps` → `unanswered: [{query, count, outcome, last_at}]` y `searches_without_results` (RF-41.20).

Son cuatro endpoints en vez de uno para que, si falla un bloque, los demás sigan funcionando (RF-41.29).

## 3. Archivos

### Backend
| Ruta | Qué hace | Cubre |
|---|---|---|
| `backend/db/migrations/V14__usage_analytics.sql` | Tablas e índices. | RF-41.1–41.8 |
| `backend/app/usage/privacy.py` | `mask_pii(text)` (correos → `[correo]`, 7 o más dígitos seguidos, aunque tengan espacios o guiones, → `[número]`) y `normalize_query`. | RF-41.30, 41.20 |
| `backend/app/usage/recorder.py` | `UsageRecorder`: `record_events(session, events)` y `record_chat(...)`. Enmascara, nunca lanza excepciones (las registra en el log) y llama a la purga diaria. | RF-41.6, 41.9, 41.10 |
| `backend/app/usage/stats.py` | Consultas SQL de los cuatro bloques con `at time zone 'America/Lima'` y el periodo anterior de igual duración. | RF-41.12–41.20 |
| `backend/app/usage/rate_limit.py` | Límite por cliente en memoria (60 peticiones por minuto). Se puede reutilizar la ventana deslizante de `auth/rate_limit.py`. | RF-41.7 |
| `backend/app/usage/simulate.py` | `python -m app.usage.simulate [--weeks 6] [--clear]`: genera uso verosímil (más actividad de lunes a viernes de 8 a 20 h, lugares y eventos reales y preguntas de una lista fija con resultados mixtos) con `simulated = true`. `--clear` borra solo esas filas. Sale con error si `APP_ENV != development`. | RF-41.31, 41.32 |
| `backend/app/schemas/usage.py` | Unión de eventos y modelos de respuesta de las estadísticas. | RF-41.7, 41.21 |
| `backend/app/api/usage.py` | `POST /api/usage` (público). | RF-41.1–41.5, 41.7 |
| `backend/app/api/admin_stats.py` | Los cuatro `GET` con `Depends(get_current_admin)`; 503 si la base falla; documentados en `/docs`. | RF-41.11–41.21 |
| `backend/app/api/chat.py` | Mide el tiempo, obtiene el resultado del motor y registra la consulta en `BackgroundTasks` (después de responder). Si el motor lanza una excepción, registra `error` y la vuelve a lanzar. | RF-41.6, 41.9 |
| `backend/app/rag/engine.py` | `answer()` expone el resultado (`answered`/`no_info`/`out_of_scope`) con un método `answer_with_outcome()` que devuelve `(ChatResponse, outcome)`. `answer()` sigue igual para no romper a quien ya lo usa. | RF-41.6 |
| `backend/app/rag/db.py` | Métodos `insert_usage_events`, `insert_chat_log`, `purge_usage_texts` y las consultas de estadísticas (o los delega en `usage/stats.py` con la conexión). | — |
| `backend/app/main.py` | Registra los routers y llama a la purga al arrancar. | RF-41.10 |
| `scripts/dev.sh` | Comando `stats-demo [--clear]`. | RF-41.31 |
| `scripts/export-data.sh` | Excluye `usage_events` y `chat_logs` del export a producción. | RF-41.32 |

### Web
| Ruta | Qué hace | Cubre |
|---|---|---|
| `web/src/services/api/usageApi.ts` | `sendUsage(batch)`: `fetch` con `keepalive` (sigue enviando aunque se cierre la página). | RF-41.7 |
| `web/src/lib/usage/track.ts` | `track(event)`: cola en memoria; envía cada 5 s o al llegar a 20 eventos, y también en `pagehide`. `session_id` con `crypto.randomUUID()` en `sessionStorage` (con try/catch). Traga cualquier error. Se desactiva en tests y en modo mock. | RF-41.5, 41.9 |
| `web/src/main.tsx` | `track({kind:'visit'})` al iniciar (solo fuera de `/admin`). | RF-41.5 |
| `web/src/features/map/store/useMapStore.ts` | `selectPlace(id, origin, source?)`: añade `source: 'map' \| 'search' \| 'chat' \| 'other'` y registra `place_view`. No se toca `SelectionOrigin`, que sigue controlando el vuelo de la cámara. | RF-41.1 |
| `web/src/features/map/scene/PlaceMarkers.tsx`, `components/PlaceSearch.tsx`, `features/chat/components/PlaceLinkCard.tsx` | Pasan su `source`. | RF-41.1 |
| `web/src/features/map/components/PlaceSearch.tsx` | Registra `search` tras 1 s sin escribir (si hay al menos 2 caracteres y el texto cambió) o al elegir un resultado. | RF-41.2 |
| `web/src/features/routing/store/useRouteStore.ts` | `openDialog(destinationId?, source)` guarda la fuente; `startRoute` registra `route_request`. | RF-41.3 |
| `web/src/features/map/components/PlaceCard.tsx` | Registra `event_view` por cada evento de «Próximos eventos», una vez por apertura de la ficha. | RF-41.4 |
| `web/src/services/api/adminStatsApi.ts` | Los cuatro `GET` con el cliente autenticado de HU-26. | RF-41.11 |
| `web/src/features/admin/stats/store/useStatsStore.ts` | Rango elegido y estado por bloque (`loading`/`error`/`ready`). | RF-41.23, 41.29 |
| `web/src/features/admin/stats/components/` | `RangeSelector`, `KpiRow`, `DailyChart` (líneas en SVG), `ActivityHeatmap` (rejilla 7 × 24), `RankingBars`, `GapsTable` y `StatsBlock` (envoltorio con carga, error y vacío). | RF-41.23–41.29 |
| `web/src/pages/AdminStatsPage.tsx`, `routes.tsx`, `layouts/AdminLayout.tsx` | Ruta `/admin/estadisticas` y entrada en el menú. | RF-41.22 |

## 4. Estado (stores) y comunicación
- El seguimiento no usa store: `track()` es un módulo con su propia cola, y los stores existentes solo lo llaman.
- `useStatsStore`: `{range, blocks: {summary, activity, rankings, gaps}}`. `setRange` lanza las cuatro peticiones en paralelo y cada bloque se resuelve por separado. Un 401 pasa por el manejo de sesión de HU-26.
- Clic en un lugar de un ranking → `useAdminPlacesStore.requestEdit(id)` y navegación a `/admin/lugares`; `PlacesTable` abre ese diálogo al montarse y borra el pedido (RF-41.27).

## 5. Decisiones
| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| Gráficos en SVG propio | Recharts o Chart.js | Son tres formas simples (líneas, barras, rejilla). Se evita una dependencia, igual que con Leaflet en HU-31, y los colores siguen los tokens del tema. |
| El backend registra las consultas al chat | Que las envíe la web | Solo el backend conoce el resultado real y el tiempo, y así no se puede falsear. |
| Registro en `BackgroundTasks` | Insertar antes de responder | La respuesta no espera a la base (RF-41.9). |
| Purga a `null` del texto | Borrar las filas | Los conteos se conservan (RF-41.10). |
| Lugares del chat por slug (`text[]`) | FK a `places.id` | El motor todavía devuelve slugs (HU-29 pendiente); el join se hace por `places.slug`. |
| `simulated` en cada fila | Tablas aparte para la demostración | El panel no distingue los datos y `--clear` los borra con un solo `delete`. |
| Agregación en SQL al vuelo | Tablas de resúmenes precalculados | Con el volumen esperado (miles de filas al mes) los índices bastan. Se revisa si algún bloque supera 500 ms. |

## 6. Estrategia de pruebas
| Requisito | Test |
|---|---|
| RF-41.30, 41.20 | `backend/tests/test_usage_privacy.py` › «RF-41.30: enmascara DNI, teléfono con espacios y correo» |
| RF-41.7 | `backend/tests/test_usage_api.py` › tipos válidos → 204; `kind` desconocido o campo extra → 422; 21 eventos → 422; 429 al superar el límite |
| RF-41.6, 41.9 | `backend/tests/test_chat_api.py` › registra `answered`/`no_info`/`out_of_scope`/`error`, lugares y ruta; si el registro falla, el chat responde igual |
| RF-41.10 | `backend/tests/integration/test_usage.py` › la purga deja `query` en null a los 90 días y conserva la fila |
| RF-41.11–41.21 | `backend/tests/integration/test_usage_stats.py` › datos fijos → KPIs, periodo anterior, días en cero, matriz en hora de Lima, rankings, «nunca mencionados» y huecos; 401 sin token; 422 con rango de más de 365 días |
| RF-41.31, 41.32 | `backend/tests/integration/test_usage_simulate.py` › genera filas `simulated`, `--clear` las borra sin tocar las reales y se niega con `APP_ENV=production` |
| RF-41.1–41.5, 41.9 | `web/src/lib/usage/track.test.ts` (lotes, `pagehide`, errores tragados, `session_id`) y los tests de `useMapStore`, `useRouteStore`, `PlaceSearch` y `PlaceCard` › «RF-41.N: registra …» |
| RF-41.22–41.29 | `AdminStatsPage.test.tsx`, `KpiRow.test.tsx` (color de mejora, invertido para el % sin respuesta), `DailyChart.test.tsx`, `ActivityHeatmap.test.tsx`, `RankingBars.test.tsx` (clic → edición), `StatsBlock.test.tsx` (un bloque con error no afecta a los otros) |

A mano: el escenario 5 (apagar el backend y usar la web), el escenario 8 (`./scripts/dev.sh stats-demo` y revisar el panel en el navegador, en claro y oscuro) y revisar en `psql` que no se guarda ninguna IP.

## 7. Riesgos y dependencias
- **Datos simulados en producción:** se evita con la verificación de `APP_ENV` y la exclusión en `export-data.sh`. Hay que confirmar que en el VPS `APP_ENV` no es `development`.
- **Bloqueadores de anuncios:** pueden bloquear `/api/usage`. Se acepta: es analítica aproximada y la web sigue funcionando.
- **Un mismo visitante cuenta como varias visitas** si abre varias pestañas (decidido en la pregunta 3).
- **HU-29:** cuando el asistente use ids numéricos, `chat_logs.place_slugs` podrá pasar a ids; los datos antiguos se resuelven por slug.
- **HU-33:** si crea una ficha propia de evento, debe llamar a `track({kind:'event_view'})`.

## 8. Historial
- 2026-11-30 · Plan creado.
- 2026-11-30 · Ejecutado. Cambios frente al plan:
  - **Sin claves foráneas** en `usage_events.place_id`/`event_id`: `deploy.sh restore` hace `truncate places, events … cascade` y con FK borraría todo el registro de producción. Al registrar, un id inexistente se guarda como null; las estadísticas hacen join, así que un lugar borrado no aparece. Hay un test de integración para esto.
  - **`fetch` con `keepalive` en lugar de `sendBeacon`:** un beacon con `Content-Type: application/json` hacia otro origen lo bloquea el navegador.
  - **Edición desde «Estadísticas» por el store (`requestEdit`) y no por `?edit=`:** la tabla de lugares no depende del router y sus tests no lo montan.
  - **El número de resultados de la búsqueda** sale de `PlaceCombobox` con la nueva prop `onResultsChange`.
  - **Las búsquedas se guardan normalizadas** (sin tildes ni mayúsculas) para agruparlas.
  - **`tests/conftest.py` reemplaza el registrador** por uno en memoria: los tests del chat escribían en la base de desarrollo si `DATABASE_URL` estaba definida.
  - **Colores de las series** (`--color-series-1..3`) validados con el validador de paletas (CVD ΔE ≥ 12). En claro dos quedan bajo 3:1 de contraste, por eso el gráfico tiene leyenda, tooltip y vista de tabla.
- 2026-11-30 · Datos simulados en el despliegue de prueba:
  - `app.usage.simulate` acepta `--allow-production`, que solo pasa `./scripts/deploy.sh stats-demo` tras pedir confirmación (`--yes` la omite y `--clear` no la pide).
  - Descartada una migración: Flyway la aplicaría en todos los entornos y los datos falsos quedarían para siempre en la producción real.
  - El comando abre su propia conexión en vez de la compartida de `get_database`: al cerrarla dejaba inservible el pool cacheado si se llamaba dos veces en el mismo proceso.
