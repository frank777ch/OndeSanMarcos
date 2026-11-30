# HU-46 · Tareas

- **Spec:** [spec.md](spec.md) · **Plan:** [plan.md](plan.md)

> En el orden en que se ejecutan. Cada tarea apunta a los requisitos que cubre; se marca `[x]` al terminar.

## Tareas
### Backend
- [x] T1 · `mention_spans` en `PlaceDirectory` y `split_route` en `intent.py`; tests (RF-46.2, 46.3, 46.5)
- [x] T2 · `RouteInfo`/`ChatResponse.route`; `prepare`/`finish`/`_compose` con origen y destino; tests (RF-46.1–46.5)
- [x] T3 · Origen `chat` en las estadísticas (schema y simulación); tests (RF-46.15)

### Web
- [x] T4 · `route` en la API, los tipos y el store del chat (RF-46.2, 46.10)
- [x] T5 · «Cómo llegar» en `PlaceLinkCard` y en la tarjeta del destino de `AssistantMessage`; tests (RF-46.6, 46.7, 46.10)
- [x] T6 · `openDialog` desde el chat: origen, «Mi ubicación» o vacío; `track` con `chat`; etiqueta «Chat» en el panel; tests (RF-46.8, 46.9, 46.15)
- [x] T7 · Salida por la puerta más cercana en `planRoute`, store y `RouteResult`; tests (RF-46.11–46.14)
- [x] T8 · READMEs del backend y de la web

### Prueba manual (la haces tú)
- [ ] T9 · Escenarios 1 a 4 con Gemini real; escenario 5 con la ubicación simulada fuera del campus

## Verificación final
- [x] Backend: 772 pruebas en verde, integración incluida (Postgres real)
- [x] Web: 774 pruebas en verde; `lint`, `vite build` y `tsc -b` sin errores nuevos
- [ ] Escenarios de `spec.md` comprobados (anotar los que son manuales)
- [ ] `spec.md` en «Implementada»; tabla resumen y título en `../../histories.md` con ✅; estado en `../../mejoras-asistente.md`
- [ ] Commit `feat(web): HU-46 …` con spec, plan, task y código

## Pendiente / notas
- Estadísticas: antes, cada pregunta de ruta del chat (`chat_logs.draw_route`) contaba como ruta «Asistente», aunque la web nunca la trazaba. Ahora solo cuentan las rutas iniciadas (`route_request` con origen `chat`); si no, se contarían dos veces. Los datos viejos de preguntas de ruta dejan de sumar.
- La etiqueta «Asistente» para el origen `chat` ya existía en el panel (`ORIGIN_LABELS`).
- Con la puerta, el campo de origen pasa a la puerta: si después se cambia el destino, la ruta se recalcula desde la puerta.
