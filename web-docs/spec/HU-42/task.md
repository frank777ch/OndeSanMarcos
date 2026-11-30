# HU-42 · Tareas

- **Spec:** [spec.md](spec.md) · **Plan:** [plan.md](plan.md)

> En el orden en que se ejecutan. Cada tarea apunta a los requisitos que cubre; se marca `[x]` al terminar.

## Tareas

### Backend: asistente
- [x] T1 · `ChatTurn` e `history` en `ChatRequest`, con límites y tests de 422 (RF-42.12, 42.13)
- [x] T2 · `llm.py`: `_complete` común en los proveedores, `rewrite_question` con `REWRITE_PROMPT`, `TemplateLLM.rewrite_question → None`, historial en `build_prompt`; tests (RF-42.4, 42.8)
- [x] T3 · `rag/followup.py`: `resolve_question` con reescritura validada y regla de respaldo; tests (RF-42.4, 42.6, 42.9, 42.10)
- [x] T4 · `engine.py`: resolver antes de los guardrails, pregunta resuelta en todo el pipeline, `EngineAnswer`; tests de los escenarios 1 a 4 (RF-42.5–42.7, 42.11)
- [x] T5 · `api/chat.py`: pasar `history` y `understood` (RF-42.14)

### Backend: registro y estadísticas
- [x] T6 · Migración `V15__chat_logs_understood.sql` (RF-42.14)
- [x] T7 · `record_chat` con `understood_query` enmascarada (solo si cambió), purga a 90 días; tests (RF-42.14)
- [x] T8 · Huecos agrupados por pregunta original y entendida; `understood_query` en la API; test de integración (RF-42.15)
- [x] T9 · Preguntas de seguimiento en `simulate.py` (RF-42.15)

### Web
- [x] T10 · `chatApi.ts`: `history` opcional en el cuerpo; tests (RF-42.1, 42.12)
- [x] T11 · `useChatStore`: historial de los últimos 6 mensajes y `lastHistory` para «Reintentar»; tests (RF-42.1–42.3)
- [x] T12 · Panel: `understood_query` → `understood` en la API y «Entendida como: …» en `GapsTable`; tests (RF-42.15)
- [x] T13 · README del backend y de la web (contrato con `history`)

### Prueba manual
- [x] T14 · Escenarios 1 a 4 con Gemini real y escenario 7 en el panel

## Verificación final
- [x] Backend: 649 pruebas en verde, integración incluida (Postgres real)
- [x] Web: 93 archivos / 719 pruebas en verde; `oxlint` sin avisos; `vite build` correcto; `tsc -b` sin errores nuevos
- [x] Escenarios de `spec.md` comprobados (1 a 4 y 7, a mano; 5 y 6, con tests de RF-42.3 y RF-42.9)
- [x] `spec.md` en «Implementada»; tabla resumen y título en `../../histories.md` con ✅
- [x] Commit `feat(web): HU-42 …` con spec, plan, task y código

## Pendiente / notas
- Para la prueba manual hace falta la migración V15 en la base de desarrollo: `./scripts/dev.sh up` la aplica (lo corres tú). Para ver el escenario 7 con datos simulados, vuelve a correr `./scripts/dev.sh stats-demo`.
- Ya comprobado con Gemini real (sin querer, desde una consola que cargó `backend/.env`): «¿Y a qué hora abre?» se reescribió como «¿A qué hora abre la Biblioteca Central…?», y cuando Gemini respondió 429 se usó la regla de respaldo sin error (RF-42.9).
- El plan gratuito de Gemini permite 5 generaciones por minuto con `gemini-2.5-flash`. Cada pregunta de seguimiento gasta dos (reescritura y respuesta), así que el límite se alcanza antes.
