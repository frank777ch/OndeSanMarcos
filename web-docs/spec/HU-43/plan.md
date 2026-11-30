# HU-43 · Plan técnico

- **Spec:** [spec.md](spec.md)
- **Estado:** Ejecutado

> `plan.md` dice **cómo** se construye lo que pide `spec.md`: diseño, archivos y decisiones. No repite los requisitos; los referencia por ID.

## 1. Enfoque
- El motor se parte en dos fases:
  - **preparar:** seguimiento (HU-42), guardrails, búsqueda y lugares;
  - **redactar:** el LLM.
- `POST /api/chat/stream` hace la fase de preparar *antes* de empezar a responder. Así sus errores siguen dando 503 como hoy (RF-43.15). Después devuelve un flujo de líneas JSON (NDJSON):
  - un `delta` por cada trozo de texto del LLM;
  - un `done` con la `ChatResponse` completa, la misma de `POST /api/chat`.
- La web lee el flujo con `fetch` y un lector del cuerpo, pinta los `delta` y, con `done`, reemplaza el texto por el final y muestra las tarjetas. Así el texto final es idéntico por construcción (RF-43.5).

## 2. Datos y tipos
- **Flujo** (`application/x-ndjson`), una línea por evento:
  - `{"type": "delta", "text": "…"}`
  - `{"type": "done", "response": ChatResponse}`
  - `{"type": "error", "message": "…"}`: fallo a mitad. El mensaje es legible; nunca lleva el detalle técnico.
- **Motor:**
  - `prepare(original, history) -> Prepared`, con `query`, `understood`, `contexts`, `places`, `draw_route` y `early: EngineAnswer | None`. `early` es la respuesta ya decidida, sin LLM: fuera de tema, sin información, o lugares sin contexto.
  - `finish(prepared, body) -> EngineAnswer`: compone el texto (`_compose`) y arma la `ChatResponse`.
  - `answer_with_outcome` = `prepare` + `generate` + `finish`, con el mismo comportamiento que hoy.
- **LLM:** `generate_stream(query, contexts, history) -> Iterator[str]`.
  - En `_ChatLLM`, un `_stream` por proveedor: Gemini `generate_content_stream`, OpenAI `stream=True` y Anthropic `messages.stream`.
  - `TemplateLLM` da `generate()` en un solo trozo.
- **Web:**
  - `streamChatQuery(query, history, onDelta) -> Promise<ChatResponse>`.
  - En el store, el mensaje del asistente gana `state?: 'streaming' | 'incomplete'`.

## 3. Archivos
| Ruta | Qué hace | Cubre |
|---|---|---|
| `backend/app/rag/engine.py` | `Prepared`, `prepare`, `finish`; `answer_with_outcome` sobre ellos | RF-43.4, 43.5 |
| `backend/app/rag/llm.py` | `generate_stream` y `_stream` en los tres proveedores; `TemplateLLM` en un trozo | RF-43.1, 43.4 |
| `backend/app/api/chat.py` | `POST /api/chat/stream`: preparar, luego `StreamingResponse` con NDJSON; registro al terminar o al fallar | RF-43.1, 43.13–43.15 |
| `web/src/services/api/client.ts` | `postStream(endpoint, body, onLine, { idleMs })`: mismos errores HTTP que `request`, lectura por líneas y temporizador de inactividad | RF-43.9, 43.12 |
| `web/src/services/api/chatApi.ts` | `streamChatQuery`: parsea eventos, llama a `onDelta`, devuelve la respuesta de `done`; `StreamCutError` si se corta | RF-43.1, 43.10 |
| `web/src/features/chat/mock/mockChat.ts` | El mock también entrega el texto por palabras | RF-43.1 (escenario 5) |
| `web/src/features/chat/store/useChatStore.ts` | Mensaje en curso, final con `done`, incompleto si se corta, reintento que lo reemplaza, historial sin incompletos | RF-43.2, 43.3, 43.6, 43.10, 43.11 |
| `web/src/features/chat/components/MessageList.tsx` | «escribiendo…» solo hasta el primer texto; `aria-busy` en el log mientras escribe; scroll según el largo del texto | RF-43.2, 43.7, 43.8 |
| `web/src/features/chat/components/AssistantMessage.tsx` | Tarjetas solo al terminar; marca de respuesta incompleta | RF-43.3, 43.10 |
| `web/src/features/chat/components/ChatError.tsx` | Mensaje «La respuesta se cortó» cuando hay texto parcial | RF-43.10 |
| READMEs del backend y de la web | Contrato del flujo | — |

## 4. Estado y comunicación
- **Store, `run(query, history)`:**
  - `onDelta`:
    - con el primer trozo añade el mensaje `{ role: 'assistant', text, places: [], state: 'streaming' }`;
    - los siguientes concatenan `text`;
    - `status` sigue en `'sending'` todo el tiempo (RF-43.6).
  - Al resolver: el mensaje queda con `text = response.answer`, `places` y sin `state`. Si no hubo `delta` (respuesta de una sola parte), se añade ahí.
  - Al fallar:
    - si hay mensaje en curso → `state: 'incomplete'`, `status: 'error'` y `error: 'La respuesta se cortó. Inténtalo de nuevo.'`;
    - si no → igual que hoy (RF-43.9).
  - `retry()` quita el mensaje incompleto antes de reenviar (RF-43.10).
  - `historyOf` omite los mensajes con `state` (RF-43.11).
  - Se mantiene `currentRequest` para descartar trozos de una consulta vieja.
- **Accesibilidad (RF-43.8):** el contenedor `role="log"` lleva `aria-busy="true"` mientras hay un mensaje en curso. Los lectores esperan a que termine para anunciar.
- **Scroll (RF-43.7):** `changeKey` pasa a incluir el largo del texto del último mensaje; `useStickToBottom` ya respeta si el visitante subió.
- **Backend, `/api/chat/stream`:**
  1. Valida `ChatRequest`.
  2. `engine.prepare(...)`: un `RagProviderError` da 503, igual que hoy.
  3. Devuelve un `StreamingResponse` con un generador síncrono:
     - si hay `early`: un `delta` con todo el texto (RF-43.4) y luego `done`;
     - si no: un `delta` por trozo de `generate_stream`, luego `finish` y `done`.
  4. El registro (`record_chat`) se hace en el `finally` del generador, con el resultado, la pregunta entendida y el tiempo total. Si el LLM falló, se registra como `error` y se emite el evento `error` (RF-43.14).
  - Cabeceras: `Cache-Control: no-cache` y `X-Accel-Buffering: no`, para que ningún proxy junte el flujo.

## 5. Decisiones
| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| NDJSON sobre `POST` con `fetch` | Server-Sent Events con `EventSource` | `EventSource` solo hace `GET`, y la consulta lleva cuerpo (historial de HU-42). NDJSON se parsea con `JSON.parse` por línea |
| `done` trae la respuesta completa y la web reemplaza el texto | Confiar en la suma de los trozos | Garantiza RF-43.5: espacios y la invitación final salen de `_compose`, como hoy |
| Preparar antes de empezar el flujo | Todo dentro del generador | Los errores de configuración y de base vacía siguen siendo 503 con su mensaje (RF-43.15); una vez enviado el 200 ya no se puede cambiar el código |
| `aria-busy` en el log | Ocultar el mensaje en curso a los lectores (`aria-hidden`) | `aria-busy` es el mecanismo estándar para «espera a que termine»; quitar `aria-hidden` no garantiza el anuncio |
| La web usa solo el flujo; `sendChatQuery` se retira | Mantener las dos llamadas en la web | Una sola ruta que probar; el backend mantiene `/api/chat` (RF-43.13) |
| Temporizador de inactividad de 30 s (`Config.api.timeoutMs`) en lugar del tiempo total | Tiempo máximo total | Una respuesta larga que sigue llegando no debe cortarse (RF-43.12) |

## 6. Estrategia de pruebas
| Requisito | Test |
|---|---|
| RF-43.1, 43.5 | `test_chat_stream.py` › los `delta` concatenados y el `done` igual a `/api/chat` (con un LLM falso de varios trozos) |
| RF-43.4 | `test_chat_stream.py` › fuera de tema: un solo `delta` y `done` |
| RF-43.13 | `test_chat_api.py` sigue en verde; `test_chat_stream.py` › 422 con el mismo cuerpo inválido |
| RF-43.14 | `test_chat_stream.py` › registro con resultado, pregunta entendida y tiempo; un LLM que falla a mitad → evento `error` y registro `error` |
| RF-43.15 | `test_chat_stream.py` › `RagProviderError` en preparar → 503 JSON |
| RF-43.9, 43.12 | `client.test.ts` › `postStream`: errores HTTP, red e inactividad |
| RF-43.1, 43.10 | `chatApi.test.ts` › eventos `delta`/`done`; corte sin `done` → `StreamCutError` |
| RF-43.2, 43.3, 43.6 | `useChatStore.test.ts` y `MessageList.test.tsx` › mensaje en curso, «escribiendo…» hasta el primer trozo, tarjetas al final |
| RF-43.10, 43.11 | `useChatStore.test.ts` › incompleto, reintento que lo reemplaza, historial sin incompletos |
| RF-43.7, 43.8 | `MessageList.test.tsx` › `aria-busy` mientras escribe; scroll con el texto creciendo |
| Escenario 5 | `mockChat.test.ts` › el mock entrega varias partes |

**A mano:** escenarios 1 y 4 con Gemini real; el escenario 3 cortando la red en las herramientas del navegador.

## 7. Riesgos y dependencias
- **Proxy:** Traefik no acumula respuestas por defecto. Las cabeceras de §4 cubren a otros proxies. Hay que comprobarlo en el despliegue de prueba.
- **Hilos:** el generador síncrono ocupa un hilo del pool de Starlette mientras dura la respuesta, igual que hoy la petición completa.
- **Cuota de Gemini:** sin cambio. Una respuesta por flujo es una sola generación.
- **Trozos de Gemini:** llegan cada pocas palabras, no letra a letra. Es suficiente para RF-43.1.

## 8. Historial
- 2026-11-30 · Plan creado.
- 2026-11-30 · Ejecutado. Cambios respecto al plan:
  - En la web no se crea `streamChatQuery`: `sendChatQuery(query, history, onDelta?)` pasa a usar el flujo. Así los tests y las llamadas existentes no cambian; una respuesta sin trozos se trata como de una sola parte.
  - `ChatError` no cambia: el mensaje «La respuesta se cortó» lo pone el store.
  - Si el visitante cierra la página a mitad, la consulta se registra con su resultado (lo que se estaba respondiendo), no como `error`: no es un fallo del proveedor.
  - RF-04.19 («el mock responde a los 700 ms») pasa a ser «el mock empieza a escribir a los 700 ms».
- 2026-11-30 · RF-43.16 (ritmo constante), en `useChatStore`: los trozos se acumulan y un temporizador de 30 ms los va mostrando.
  - Ritmo base de 70 caracteres/s; acelera si el texto pendiente quedaría más de 1,5 s por detrás.
  - El final (`done`) espera a que se vacíe; un corte muestra de una vez lo pendiente.
  - Sin ritmo con `prefers-reduced-motion`.
  - Los componentes no cambian. Los tests de qué se muestra fijan `reveal.charsPerSecond = 0`, y los del ritmo usan temporizadores falsos.
