# HU-43 · Tareas

- **Spec:** [spec.md](spec.md) · **Plan:** [plan.md](plan.md)

> En el orden en que se ejecutan. Cada tarea apunta a los requisitos que cubre; se marca `[x]` al terminar.

## Tareas

### Backend
- [x] T1 · `engine.py`: `Prepared`, `prepare` y `finish`; `answer_with_outcome` sobre ellos sin cambiar su comportamiento (RF-43.4, 43.5)
- [x] T2 · `llm.py`: `generate_stream` con `_stream` en Gemini, OpenAI y Anthropic; `TemplateLLM` en un trozo; tests (RF-43.1, 43.4)
- [x] T3 · `POST /api/chat/stream` con NDJSON, cabeceras, 503 antes del flujo y evento `error` a mitad; tests (RF-43.1, 43.13, 43.15)
- [x] T4 · Registro al terminar o al fallar (resultado, pregunta entendida y tiempo total); tests (RF-43.14)

### Web
- [x] T5 · `client.ts`: `postStream` con lectura por líneas y temporizador de inactividad; tests (RF-43.9, 43.12)
- [x] T6 · `chatApi.ts`: `sendChatQuery` pasa a usar el flujo (con `onDelta`) y `StreamCutError`; tests (RF-43.1, 43.10)
- [x] T7 · Mock por palabras; test (escenario 5)
- [x] T8 · `useChatStore`: mensaje en curso, final con `done`, incompleto, reintento y historial; tests (RF-43.2, 43.3, 43.6, 43.10, 43.11)
- [x] T9 · `MessageList`, `AssistantMessage` y `ChatError`: indicador, `aria-busy`, scroll, tarjetas al final, marca de incompleto; tests (RF-43.2, 43.3, 43.7, 43.8, 43.10)
- [x] T10 · README del backend y de la web (contrato del flujo)
- [x] T10b · Ritmo constante al mostrar el texto en `useChatStore`; tests (RF-43.16)

### Prueba manual
- [x] T11 · Escenarios 1 y 4 con Gemini real; escenario 3 cortando la red en el navegador

## Verificación final
- [x] Backend: 657 pruebas en verde, integración incluida (Postgres real)
- [x] Web: 93 archivos / 745 pruebas en verde; `oxlint` sin avisos; `vite build` correcto; `tsc -b` sin errores nuevos
- [x] Escenarios de `spec.md` comprobados (1, 3 y 4, a mano; 2 y 5, con tests de RF-43.4 y del mock)
- [x] `spec.md` en «Implementada»; tabla resumen y título en `../../histories.md` con ✅; estado en `../../mejoras-asistente.md`
- [x] Commit `feat(web): HU-43 …` con spec, plan, task y código

## Pendiente / notas
- Comprobar en el despliegue de prueba que el flujo llega por partes a través de Traefik.
