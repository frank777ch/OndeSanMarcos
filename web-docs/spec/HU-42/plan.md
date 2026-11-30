# HU-42 · Plan técnico

- **Spec:** [spec.md](spec.md)
- **Estado:** Ejecutado

> `plan.md` dice **cómo** se construye lo que pide `spec.md`: diseño, archivos y decisiones. No repite los requisitos; los referencia por ID.

## 1. Enfoque
- La web añade `history` (los últimos 6 mensajes) al cuerpo de `POST /api/chat`.
- Antes de los guardrails, el motor pasa por un paso nuevo: **resolver la pregunta**. Sin historial, o si la pregunta nombra un lugar, la deja igual. Si no, le pide al LLM que la reescriba para que se entienda sola. Si no hay LLM o la reescritura falla, aplica una regla simple: si la pregunta parece de seguimiento, hereda el último lugar de la conversación.
- Todo el pipeline usa la pregunta resuelta: guardrails, búsqueda, lugares e intención de ruta. La redacción recibe además el historial.
- El registro de HU-41 guarda la pregunta resuelta en una columna nueva, y el panel la muestra en «Preguntas sin respuesta».

## 2. Datos y tipos
- **Petición** (`schemas/chat.py`):
  - `ChatTurn { role: "user" | "assistant", text: str }`, con `text` de 1 a 2000 caracteres;
  - `ChatRequest.history: list[ChatTurn] = []`, como mucho 6 (RF-42.12, 42.13).
  - La respuesta no cambia.
- **Motor:** `answer_with_outcome(query, history=())` devuelve un dataclass `EngineAnswer(response, outcome, understood)`. `understood` es la pregunta resuelta, o `None` si no cambió. Sustituye a la tupla de HU-41.
- **LLM** (`LLMProvider`):
  - `generate(query, contexts, history=())`;
  - `rewrite_question(query, history) -> str | None`. Devuelve `None` cuando el proveedor no puede reescribir (`TemplateLLM`).
- **Migración** `V15__chat_logs_understood.sql`: `alter table chat_logs add column understood_query text`. No hace falta índice.
- **API de estadísticas:** `UnansweredQuery.understood_query: str | None` (`understoodQuery` en la web).
- **Web:**
  - `ChatTurn { role: 'user' | 'assistant'; text: string }`;
  - `sendChatQuery(query, history = [])`;
  - `Gap.understood?: string`.

## 3. Archivos
| Ruta | Qué hace | Cubre |
|---|---|---|
| `backend/db/migrations/V15__chat_logs_understood.sql` | Columna `understood_query` | RF-42.14 |
| `backend/app/schemas/chat.py` | `ChatTurn` y `history` con sus límites | RF-42.12, 42.13 |
| `backend/app/rag/followup.py` (nuevo) | `resolve_question(query, history, places, llm)`: cuándo reescribir, validación de la reescritura y regla de respaldo | RF-42.4, 42.6, 42.9, 42.10 |
| `backend/app/rag/llm.py` | `REWRITE_PROMPT`, historial en `build_prompt`, `rewrite_question` en los tres proveedores (con un `_complete` común) y `TemplateLLM` | RF-42.4, 42.8 |
| `backend/app/rag/engine.py` | Resuelve la pregunta antes de los guardrails; usa la pregunta resuelta en todo el pipeline; `EngineAnswer` | RF-42.5–42.7, 42.11 |
| `backend/app/api/chat.py` | Pasa `history` al motor y `understood` al registro | RF-42.14 |
| `backend/app/usage/recorder.py`, `app/rag/db.py` | Guardar `understood_query` (enmascarada), purgarla a los 90 días | RF-42.14 |
| `backend/app/usage/stats.py`, `app/schemas/usage.py` | Huecos agrupados por pregunta original y entendida; devolver la entendida | RF-42.15 |
| `backend/app/usage/simulate.py` | Algunas preguntas de seguimiento simuladas, para que el panel muestre el caso | RF-42.15 |
| `web/src/services/api/chatApi.ts` | Enviar `history` cuando no está vacío | RF-42.1, 42.12 |
| `web/src/features/chat/store/useChatStore.ts` | Armar el historial; guardarlo para «Reintentar» | RF-42.1–42.3 |
| `web/src/services/api/adminStatsApi.ts`, `features/admin/stats/types.ts` | Mapear `understood_query` | RF-42.15 |
| `web/src/features/admin/stats/components/GapsTable.tsx` | Mostrar «Entendida como: …» bajo la pregunta | RF-42.15 |
| READMEs del backend y de la web | Contrato con `history` | — |

## 4. Estado y comunicación
- **`useChatStore.send(text)`:**
  - antes de añadir el mensaje del visitante, toma `messages.slice(-6)` como `{ role, text }`;
  - guarda ese historial en `lastHistory`, junto a `lastQuery`;
  - `retry()` reenvía `lastQuery` con `lastHistory` (RF-42.2).
- Los errores no son mensajes del store (son `status` + `error`), así que nunca entran en el historial.
- La conversación vive solo en memoria (RF-42.3): no se añade persistencia.
- **Flujo en el backend:**
  1. `resolve_question` decide qué pregunta usar.
  2. Guardrails sobre la pregunta resuelta, con la excepción de RF-29.14 (lugar nombrado).
  3. Búsqueda.
  4. `_detect_places` sobre la pregunta resuelta.
  5. `wants_route` sobre la pregunta resuelta.
  6. `generate(resuelta, contexts, history)`.
- **`resolve_question`:**
  1. Sin historial → la pregunta tal cual.
  2. Si `places.find(query)` encuentra algo → la pregunta tal cual. Nombra un lugar, así que se sostiene sola.
  3. `llm.rewrite_question(query, history)`:
     - si da texto válido (una línea, de 1 a 300 caracteres) → ese texto;
     - si da `None` o lanza una excepción (se registra con `logger.warning`) → paso 4.
  4. Respaldo. Si la pregunta parece de seguimiento (empieza por «y» o tiene ≤ 4 palabras) y hay un lugar en el historial (`places.find` sobre los mensajes, del último al primero), devuelve `f"{query} ({lugar.name})"`. Si no, la pregunta tal cual.
- **`REWRITE_PROMPT`** pide:
  - reescribir la última pregunta para que se entienda sin la conversación, en español;
  - devolverla igual si ya se entiende sola o cambia de tema;
  - responder solo con la pregunta.
  - Se llama con `temperature=0` y un tope de 100 tokens.
- **Historial en el prompt** (`build_prompt`): la sección «Conversación anterior» va antes del contexto, con cada mensaje recortado a 600 caracteres. Se mantiene la instrucción de responder solo con el contexto oficial (RF-42.8).

## 5. Decisiones
| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| Reescribir con el LLM solo si hay historial y la pregunta no nombra un lugar | Reescribir siempre | La mayoría de las primeras preguntas y las que nombran un lugar no lo necesitan; ahorra cuota y latencia (pregunta abierta 1) |
| Regla de respaldo solo para preguntas que parecen de seguimiento («y…» o ≤ 4 palabras) | Heredar el lugar en cualquier pregunta sin lugar | Heredar siempre haría pasar los guardrails a «¿quién ganó el partido?» por el nombre del lugar añadido (escenario 4) |
| Validar la reescritura (una línea, ≤ 300 caracteres) y si no, respaldo | Usar lo que devuelva el LLM | Un LLM puede responder la pregunta en vez de reescribirla; eso no debe entrar a los guardrails como pregunta |
| `EngineAnswer` dataclass | Tupla de 3 elementos | Los llamantes no dependen del orden; se puede crecer sin romperlos |
| Columna `understood_query` y agrupar huecos por `(query_norm, lower(understood_query))` | Agrupar solo por la pregunta original | «¿y a qué hora abre?» del comedor y de la biblioteca son huecos distintos |
| La web solo envía `history` si no está vacío | Enviar siempre `[]` | Cuerpo igual al actual en la primera pregunta (RF-42.12) |
| El mock de la web (`VITE_USE_MOCK_CHAT`) ignora el historial | Implementar el seguimiento también en el mock | El mock es solo de demostración sin backend; RF-42.10 se cumple en el backend con `TemplateLLM` |

## 6. Estrategia de pruebas
| Requisito | Test |
|---|---|
| RF-42.1, 42.2 | `useChatStore.test.ts` › «RF-42.1: envía los últimos 6 mensajes», «RF-42.2: el reintento reenvía el mismo historial» |
| RF-42.3 | `useChatStore.test.ts` › «RF-42.3: un store nuevo empieza sin historial» |
| RF-42.12 | `chatApi.test.ts` › «RF-42.12: sin historial el cuerpo es solo `query`»; `test_chat_api.py` › sin `history` responde igual |
| RF-42.13 | `test_chat_api.py` › 422 con 7 mensajes, rol desconocido o texto > 2000 |
| RF-42.4, 42.5, 42.7 | `test_engine.py` con un LLM falso que reescribe › escenario 1 (horario y tarjeta de la biblioteca) |
| RF-42.6 | `test_engine.py` › cambio de tema: solo la tarjeta nueva |
| RF-42.9 | `test_followup.py` › el LLM lanza una excepción → respaldo; reescritura inválida → respaldo |
| RF-42.10 | `test_followup.py` y `test_engine.py` con `TemplateLLM` › «¿y a qué hora abre?» hereda el lugar; «¿quién ganó el partido de ayer?» no (escenario 4) |
| RF-42.11 | `test_engine.py` › «¿y cómo llego?» tras el Rectorado → `draw_route` |
| RF-42.8 | `test_llm.py` › `build_prompt` incluye la conversación recortada y mantiene la instrucción |
| RF-42.14 | `test_usage_api.py` › registro con la pregunta entendida enmascarada; integración: columna y purga |
| RF-42.15 | integración `test_usage.py` › huecos con `understood_query`; `stats.test.tsx` › «Entendida como» |

**A mano:** escenarios 1 a 4 con Gemini real (`./scripts/dev.sh up`), y escenario 7 en el panel.

## 7. Riesgos y dependencias
- **Latencia y cuota:** una pregunta de seguimiento gasta una llamada más al LLM (rápida: 100 tokens y sin «thinking»). Solo ocurre cuando hay historial y no se nombra un lugar.
- **Historial manipulado:** el cliente podría enviar mensajes de «asistente» falsos. Solo afecta a su propia respuesta, y el prompt sigue limitando a responder con el corpus (RF-42.8).
- **Preguntas de seguimiento sin término del campus que el LLM reescribe a algo aún fuera del vocabulario** («¿y dónde almuerzo por ahí?») pueden seguir rechazándose. Lo resuelve la mejora de guardrails (`../../mejoras-asistente.md`, punto 2).
- **Cuota de Gemini:** en el plan gratuito `gemini-2.5-flash` admite 5 generaciones por minuto (se vio un 429 al probar). La reescritura gasta una de ellas; si falla por cuota se usa la regla de respaldo, pero la respuesta siguiente puede fallar igual por la misma cuota.
- **Migración V15:** se aplica sola al desplegar. Las filas anteriores quedan con `understood_query` en null.

## 8. Historial
- 2026-11-30 · Plan creado.
- 2026-11-30 · Ejecutado. Cambios respecto al plan:
  - En la web el campo del hueco se llama `understood` (no `understoodQuery`), como el resto de campos cortos de `Gap`.
  - La regla de respaldo añade el nombre completo del lugar («Biblioteca Central Pedro Zulen»).
  - El registro no guarda la pregunta entendida si solo cambian mayúsculas, tildes o signos (se compara normalizada).
