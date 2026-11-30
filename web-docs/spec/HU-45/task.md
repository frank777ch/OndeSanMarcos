# HU-45 · Tareas

- **Spec:** [spec.md](spec.md) · **Plan:** [plan.md](plan.md)

> En el orden en que se ejecutan. Cada tarea apunta a los requisitos que cubre; se marca `[x]` al terminar.

## Tareas
- [x] T1 · `rag_admit_threshold` en la configuración y en el motor, con el mínimo del umbral de relevancia (RF-45.4)
- [x] T2 · Admisión por búsqueda en `prepare`, reutilizando los fragmentos; tests (RF-45.1–45.3, 45.7–45.10)
- [x] T3 · `scope_examples.json` con unas 20 preguntas por lista; test de validez (RF-45.5, 45.6)
- [x] T4 · `calibrate_scope.py` y `dev.sh calibrate-scope`; tests con un retriever falso (RF-45.5)
- [x] T5 · README del backend (admisión, ajuste y calibración)
- [x] T5b · La reescritura puede declinar (`FUERA_DE_TEMA`) e invitación aparte tras una lista; tests (RF-45.11, 45.12)

### Calibración y prueba manual (las corres tú)
- [x] T6 · `./scripts/dev.sh calibrate-scope`; fijar `rag_admit_threshold` con el resultado y anotarlo en el plan → 0,61
- [x] T7 · Escenarios 1 a 4, 6 y 7 con Gemini real (el 6 falló al principio y se arregló en T5b)

## Verificación final
- [x] Backend: 757 pruebas en verde, integración incluida (Postgres real)
- [x] Escenarios de `spec.md` comprobados (todos con tests; 1 a 4, 6 y 7 además a mano con Gemini real; el 5 es la calibración)
- [x] `spec.md` en «Implementada»; tabla resumen y título en `../../histories.md` con ✅; estado en `../../mejoras-asistente.md`
- [x] Commit `feat(web): HU-45 …` con spec, plan, task y código

## Pendiente / notas
- Calibración: las 6 preguntas del campus que quedan rechazadas con 0,61 (cajero, imprimir, teatro, cargar el celular, estacionar, sacar dinero) se vigilan en el panel. Si se repiten, se suman palabras al vocabulario o información al corpus.
- El ejemplo del plan («¿dónde puedo almorzar?» con el motor mock) no sirve: la bolsa de palabras da 0 a «almorzar». RF-45.10 se prueba con el motor mock y umbrales bajos («¿hay atención médica?»).
- `scope_examples.json` tiene 22 preguntas por lista. Se quitaron 7 candidatas del campus que ya pasaban por palabras («gimnasio», «médico», «psicólogo», «leer»…).
- Tras desplegar, comparar en el panel el % de «fuera de tema» de la semana anterior y la siguiente.
