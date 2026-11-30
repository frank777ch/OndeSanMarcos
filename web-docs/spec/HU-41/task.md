# HU-41 · Tareas

- **Spec:** [spec.md](spec.md) · **Plan:** [plan.md](plan.md)

> En el orden en que se ejecutan. Cada tarea apunta a los requisitos que cubre; se marca `[x]` al terminar.

## Tareas

### Backend: registro
- [x] T1 · Migración `V14__usage_analytics.sql` con `usage_events` y `chat_logs` (RF-41.1–41.8)
- [x] T2 · `usage/privacy.py`: `mask_pii` y `normalize_query`, con tests (RF-41.30, 41.20)
- [x] T3 · Métodos de base (`insert_usage_events`, `insert_chat_log`, `purge_usage_texts`) y `UsageRecorder` que nunca lanza excepciones (RF-41.9, 41.10)
- [x] T4 · Esquemas de `schemas/usage.py` y `POST /api/usage` con límite de peticiones, con tests (RF-41.7)
- [x] T5 · `engine.answer_with_outcome()` y registro de la consulta en `api/chat.py` con `BackgroundTasks`, incluido el caso de error, con tests (RF-41.6, 41.9)
- [x] T6 · Purga al arrancar y diaria; test de integración (RF-41.10)

### Backend: estadísticas
- [x] T7 · `usage/stats.py`: resumen con periodo anterior (RF-41.13)
- [x] T8 · Serie diaria con días en cero y matriz día × hora en hora de Lima (RF-41.14, 41.15)
- [x] T9 · Rankings: lugares vistos, destinos de ruta (web + asistente), lugares del asistente, nunca mencionados y eventos (RF-41.16–41.19)
- [x] T10 · Huecos: preguntas sin respuesta y búsquedas sin resultado (RF-41.20)
- [x] T11 · `api/admin_stats.py`: los cuatro endpoints con auth, validación del rango, 503 y documentación en `/docs`; tests de integración (RF-41.11, 41.12, 41.21)

### Backend: datos simulados
- [x] T12 · `usage/simulate.py` con `--weeks` y `--clear`, verificación de `APP_ENV`, con tests (RF-41.31, 41.32)
- [x] T13 · `dev.sh stats-demo` y exclusión de las tablas de uso en `export-data.sh` (RF-41.31, 41.32)

### Web: seguimiento
- [x] T14 · `usageApi.ts` y `lib/usage/track.ts` (cola, lotes, `pagehide`, `session_id`, errores tragados), con tests (RF-41.5, 41.9)
- [x] T15 · `visit` al iniciar y `place_view` con `source` en `selectPlace` y sus tres llamadas (RF-41.1, 41.5)
- [x] T16 · `search` en `PlaceSearch` (pausa de 1 s o elección) (RF-41.2)
- [x] T17 · `route_request` en `useRouteStore` con `source` en `openDialog` (RF-41.3)
- [x] T18 · `event_view` en `PlaceCard` (RF-41.4)

### Web: panel
- [x] T19 · `adminStatsApi.ts` y `useStatsStore` con estado por bloque (RF-41.11, 41.23, 41.29)
- [x] T20 · Ruta `/admin/estadisticas`, entrada en el menú y `AdminStatsPage` con `RangeSelector` y `StatsBlock` (RF-41.22, 41.23, 41.29)
- [x] T21 · `KpiRow` con variación y color (invertido para el % sin respuesta) (RF-41.24)
- [x] T22 · `DailyChart` en SVG (RF-41.25)
- [x] T23 · `ActivityHeatmap` 7 × 24 (RF-41.26)
- [x] T24 · `RankingBars` y clic hacia la edición del lugar (`requestEdit` en el store de lugares) (RF-41.27)
- [x] T25 · `GapsTable` para preguntas sin respuesta y búsquedas sin resultado (RF-41.28)
- [x] T26 · README del backend y de la web (endpoints, `stats-demo` y privacidad)

### Prueba manual
- [x] T27 · Revisión en el navegador con `stats-demo`, más mediciones en Chromium headless (scroll, animación de la barra lateral, KPIs a 1024 y 1280 px). El escenario 5 (backend apagado) lo cubren los tests de RF-41.9; no se probó a mano

## Verificación final
- [x] Backend: 615 pruebas en verde, integración incluida (Postgres real)
- [x] Web: 93 archivos / 712 pruebas en verde; `oxlint` sin avisos; `vite build` correcto. `tsc -b` solo muestra errores que ya existían antes (CategoryChips.test, usePlacesStore.test, adminPlacesApi.test, pathfinder.ts)
- [x] Prueba contra el servidor real: login, los cuatro endpoints de estadísticas (200, < 25 ms con 14 000 filas), `POST /api/usage` guarda el texto enmascarado y responde 422 a un tipo desconocido
- [x] Escenarios de `spec.md` comprobados (el 5, con tests de RF-41.9)
- [x] `spec.md` en «Implementada»; tabla resumen y título en `../../histories.md` con ✅
- [x] Commit `feat(web): HU-41 …` con spec, plan, task y código

## Pendiente / notas
- `docker-compose.prod.yml` fija `APP_ENV: production`, así que `stats-demo` se niega a correr en el VPS.
- Las filas de prueba que los tests del chat escribieron en la base de desarrollo (3) se borraron; ya no puede volver a pasar (ver plan).
