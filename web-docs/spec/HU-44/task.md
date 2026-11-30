# HU-44 · Tareas

- **Spec:** [spec.md](spec.md) · **Plan:** [plan.md](plan.md)

> En el orden en que se ejecutan. Cada tarea apunta a los requisitos que cubre; se marca `[x]` al terminar.

## Tareas
- [x] T1 · `PlaceDirectory.mentions(text)` con tramos sin solaparse y candidatos agrupados; tests (RF-44.1, 44.4, 44.5, 44.6)
- [x] T2 · `Prepared` con `question_places` y `top_place` (RF-44.2)
- [x] T3 · `finish`: combinar, resolver ambiguas, quitar duplicados, máximo 6, ruta primero; `_compose` con la lista final; tests de los escenarios 1 a 6 (RF-44.1–44.9)
- [x] T4 · Respuesta por partes y registro con todos los lugares; tests (RF-44.10, 44.11)
- [x] T5 · README del backend (cómo se eligen las tarjetas)

### Prueba manual
- [x] T6 · Con Gemini real: preguntas que nombran varios lugares en la respuesta

## Verificación final
- [x] Backend: 674 pruebas en verde, integración incluida (Postgres real)
- [x] Web: 745 pruebas en verde (sin cambios en la web)
- [x] Escenarios de `spec.md` comprobados (todos con tests; además, prueba manual con Gemini real)
- [x] `spec.md` en «Implementada»; tabla resumen y título en `../../histories.md` con ✅; estado en `../../mejoras-asistente.md`
- [x] Commit `feat(web): HU-44 …` con spec, plan, task y código

## Pendiente / notas
- En modo mock (`TemplateLLM`) el «texto redactado» es el fragmento del corpus: también se leen sus menciones. Las pruebas existentes no cambiaron.
