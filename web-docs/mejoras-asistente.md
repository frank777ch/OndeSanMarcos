# Mejoras posibles del asistente

Revisión del asistente RAG (`backend/app/rag/` y `web/src/features/chat/`) hecha el 2026-11-30, después de cerrar HU-41. Este documento **no es una spec**: junta los problemas encontrados y las propuestas para decidir qué pasa a historia de usuario. Cada mejora que se apruebe se escribe como HU con su `spec.md`, `plan.md` y `task.md` (ver `spec/README.md`).

## Resumen

| # | Mejora | Tipo | Impacto | Esfuerzo | Historia | Estado |
|---|---|---|---|---|---|---|
| 1 | Recordar la conversación | Falla hoy | Alto | Medio | HU-42 | ✅ Hecha |
| 2 | Guardrails que no rechacen preguntas válidas | Falla hoy | Alto | Bajo | HU-45 | ✅ Hecha |
| 3 | Límite de peticiones en `/api/chat` | Riesgo | Alto | Bajo | Nueva | ⬜ Pendiente |
| 4 | «¿Cómo llego?» traza la ruta | Falla hoy | Medio | Bajo | HU-46 | 🚧 En curso |
| 5 | Respuestas en streaming | Experiencia | Medio | Medio | HU-43 | ✅ Hecha |
| 6 | Preguntas sugeridas | Experiencia | Medio | Bajo | HU-06 | ✅ Hecha |
| 7 | Eventos por fecha («¿qué hay hoy?») | Falla hoy | Medio | Medio | HU-34 | ⬜ Pendiente |
| 8 | 👍/👎 en cada respuesta | Experiencia | Medio | Bajo | Nueva (quedó fuera de HU-41) | ⬜ Pendiente |
| 9 | Caché de respuestas | Costo | Bajo | Bajo | Nueva | ⬜ Pendiente |
| 10 | Más de un lugar por respuesta | Calidad | Bajo | Bajo | HU-44 | ✅ Hecha |

Estados: ⬜ pendiente · 🚧 en curso · ✅ hecha. Al cerrar una historia se actualiza aquí.

**Orden recomendado:** 1, 2 y 3 primero. La 1 y la 2 son las que más respuestas malas van a dar con usuarios reales, y la 3 protege la cuota de Gemini antes de abrir la web al público. Después la 4, porque el backend ya hace la mitad del trabajo.

---

## Problemas que fallan hoy o son un riesgo

### 1. El asistente no recuerda la conversación

> ✅ Hecha en HU-42 (`spec/HU-42/`).

**Qué pasa.** Cada pregunta se responde aislada. La web envía solo `{ query }` (`web/src/services/api/chatApi.ts`) y el motor (`RAGEngine.answer`) no recibe nada de los turnos anteriores.

**Ejemplo.**
1. «¿Dónde queda la Biblioteca Central?» → responde bien.
2. «¿Y a qué hora abre?» → **«Solo puedo ayudarte con temas de la UNMSM…»**.

La segunda pregunta no nombra ningún lugar ni término del campus, así que los guardrails la rechazan. Comprobado con el código actual: `guardrails.check("¿y a qué hora abre?")` y `guardrails.check("¿y cómo llego?")` dan `allowed=False`.

**Propuesta.**
- La web envía los últimos 2 o 3 turnos junto con la pregunta: `{ query, history: [{ role, text }] }`.
- El backend **reescribe la pregunta** antes de los guardrails y la búsqueda: «¿y a qué hora abre?» + contexto → «horario de la Biblioteca Central».
  - **Opción simple, sin LLM:** si la pregunta no nombra un lugar, heredar el último lugar que devolvió el asistente (ya viene en `locations`).
  - **Opción completa:** una llamada corta al LLM que reescribe la pregunta. Es más robusta, pero gasta una llamada más por turno.
- Se pasa el historial también al prompt, para que la redacción sea coherente.

**Ojo.** HU-07 («Historial de conversaciones») trata de **volver a conversaciones guardadas**, no de esto. Esta sería una historia nueva.

### 2. Los guardrails rechazan preguntas válidas

> ✅ Hecha en HU-45 (`spec/HU-45/`). Umbral de admisión 0,61, calibrado con 22 + 22 preguntas. Además, con conversación abierta, la reescritura puede declinar las preguntas ajenas.

**Qué pasa.** `app/rag/guardrails.py` decide si una pregunta es del campus **solo por palabras**: un vocabulario fijo, raíces como `matricul` o `admisi` y las palabras clave de los lugares. Si no aparece ninguna, la pregunta se rechaza **sin llegar a la búsqueda semántica**. Lo único que la salva es nombrar un lugar publicado (`engine.py`, RF-29.14).

**Preguntas que hoy se rechazan** (comprobado con `guardrails.check`):

| Pregunta | ¿Pasa? |
|---|---|
| «¿Dónde puedo almorzar?» | ❌ |
| «¿Dónde imprimo?» | ❌ |
| «¿Dónde saco fotocopias?» | ❌ |
| «¿Hay cajero?» | ❌ |
| «¿Hay wifi?» | ❌ |
| «¿Qué hay hoy?» | ❌ |
| «¿Dónde está el comedor?» | ✅ (nombra un lugar) |
| «Horario de la biblioteca» | ✅ |

**Propuesta.** Usar las palabras solo como **atajo para aceptar**, no para rechazar:
1. Si hay coincidencia léxica, se acepta como ahora.
2. Si no la hay, se hace igual la búsqueda. Si algún fragmento supera el umbral de similitud (`rag_score_threshold`, hoy 0,55), la pregunta es del campus y se responde.
3. Solo si tampoco hay fragmentos relevantes se responde «solo puedo ayudarte con temas de la UNMSM».

**Costo.** Las preguntas sin palabras del campus gastan un embedding más que hoy, pero no una llamada al LLM salvo que la búsqueda encuentre algo. La caché de consultas (`embedding_cache.py`) ya evita repetir preguntas iguales.

**Cómo medirlo.** El panel de Estadísticas (HU-41) lista las «Preguntas sin respuesta» con su resultado. Las marcadas «Fuera de tema» que sí eran del campus son los falsos rechazos.

### 3. `/api/chat` no tiene límite de peticiones

**Qué pasa.** El endpoint es público, sin login. Cada pregunta gasta cuota de Gemini: un embedding y, si hay contexto, una generación. Nada impide que un script mande miles de preguntas, agote la cuota y deje el asistente caído para todos (503).

**Propuesta.**
- Un límite por cliente en memoria, como el de `POST /api/usage` (`app/usage/rate_limit.py`, ventana deslizante). Por ejemplo, 10 preguntas por minuto y 100 por hora.
- Al superarlo, 429 con `Retry-After`. La web ya tiene manejo de errores en `ChatError` y solo habría que añadir el mensaje.
- La IP solo vive en memoria, igual que en HU-41 (no se guarda).

**Requisito ya cubierto.** En producción uvicorn corre con `--proxy-headers`, así que la IP que llega es la del cliente y no la de Traefik.

### 4. «¿Cómo llego a…?» no traza la ruta

> 🚧 En curso en HU-46 (`spec/HU-46/`), ampliada con «desde … hasta …» y la salida por la puerta más cercana.

**Qué pasa.** El backend detecta la intención de ir a un lugar (`app/rag/intent.py`) y devuelve `draw_route: true` y `destination`, pero **la web los ignora**. `drawRoute` solo aparece en los tipos y en el cliente (`services/api/chatApi.ts`, `features/chat/types`). La respuesta muestra la tarjeta «Ver en el mapa» igual que cualquier otra.

**Propuesta.** Cuando `drawRoute` es `true`, la tarjeta del lugar muestra además **«Cómo llegar»**, que lleva al mapa y abre el planificador con ese destino: `useRouteStore.openDialog(placeId)`, el mismo que usa la ficha del lugar.

**Relación.** Con HU-14 («Ver la ruta»). Si se hace, `route_request` necesita un origen nuevo, `chat`, para el panel de Estadísticas (RF-41.3 hoy solo admite `planner` y `place_card`).

---

## Mejoras de experiencia

### 5. Respuestas en streaming

> ✅ Hecha en HU-43 (`spec/HU-43/`).

**Qué pasa.** La web espera la respuesta completa. Con Gemini tarda entre 1 y 4 s; con los datos simulados de HU-41, la latencia de las preguntas respondidas va de 0,6 a 4,2 s. Durante ese tiempo solo se ve el indicador de «escribiendo».

**Propuesta.** Un endpoint `POST /api/chat/stream` con Server-Sent Events: primero los lugares y si hay ruta, luego el texto en trozos. Gemini, OpenAI y Anthropic permiten streaming en sus SDK. La web va pintando el mensaje mientras llega.

**Costo.** Medio. Cambia el contrato del chat y el store de la web, y el registro de uso de HU-41 tiene que medir la latencia al terminar el stream.

### 6. Preguntas sugeridas (HU-06)

> ✅ Hecha en HU-06 (`spec/HU-06/`): 3 sugerencias al azar de una lista fija, encima de la caja de texto. Sacarlas del panel queda como mejora futura.

Ya es una historia pendiente. La bienvenida del chat (`ChatWelcome`) solo dice «¿En qué te ayudo?».

**Aporte de HU-41.** Las sugerencias pueden salir de las preguntas respondidas más frecuentes del panel de Estadísticas, en vez de una lista fija.

### 7. Eventos por fecha (HU-34)

**Qué pasa.** Los eventos ya se indexan como documentos con fecha de caducidad (V13) y el prompt incluye «Hoy es…». Pero «¿qué hay hoy?» o «¿qué eventos hay esta semana?»:
- se rechazan en los guardrails: `«¿qué hay hoy?»` da `allowed=False`; ver la mejora 2;
- aunque pasaran, la búsqueda por vectores no sabe filtrar por fecha: trae los eventos más parecidos al texto, no los de hoy.

**Propuesta.** La de HU-34: detectar la intención temporal («hoy», «mañana», «esta semana») y consultar la tabla `events` por fecha con SQL. Esos resultados se pasan al LLM como contexto, junto con lo que traiga la búsqueda por vectores.

### 8. 👍/👎 en cada respuesta

Quedó fuera de HU-41 (pregunta abierta 6). Un botón por respuesta que guarde la valoración junto a la consulta en `chat_logs` daría:
- un KPI de satisfacción en el panel;
- una lista de «respuestas marcadas como malas» para revisar el corpus.

No guarda datos personales: es un booleano sobre una fila que ya existe.

---

## Menores

### 9. Caché de respuestas

Preguntas idénticas y frecuentes («horario de la biblioteca») generan cada vez una llamada al LLM. Una caché en memoria con clave «pregunta normalizada + versión del corpus» y una vida corta (por ejemplo, 1 h) ahorra cuota y responde al instante.

**Ojo con los eventos:** la respuesta depende del día. La caché se invalida al cambiar la fecha o cuando la respuesta usó fragmentos con `expires_at`.

### 10. Más de un lugar por respuesta

> ✅ Hecha en HU-44 (`spec/HU-44/`). Cambia el enfoque: los lugares se sacan del texto de la respuesta.

`RAGEngine._detect_places` devuelve los lugares que nombra la pregunta más **solo** el del primer fragmento recuperado. Es una decisión a propósito (evita tarjetas de lugares mencionados de pasada). Pero «¿dónde hay comedores?» muestra una sola tarjeta aunque haya varios.

**Propuesta.** Si los primeros fragmentos son de lugares distintos y de la misma categoría, mostrar hasta 3 tarjetas.

---

## Cómo seguir

1. Elegir qué mejoras pasan a historia.
2. Escribir cada una como HU en `histories.md` y su carpeta `spec/HU-XX/` (spec → aprobar → plan y tareas → implementar).
3. Después de desplegar, revisar en el panel de Estadísticas si bajó el % de preguntas sin respuesta (mejoras 1, 2 y 7).
