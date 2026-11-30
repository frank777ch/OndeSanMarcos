# HU-42 · El asistente entiende preguntas de seguimiento

- **Estado:** Implementada
- **Historia:** ver `../../histories.md#hu-42`
- **Depende de:** HU-05 (asistente). Se relaciona con HU-41: el registro de consultas y el panel de estadísticas.
- **Archivos hermanos:** [plan.md](plan.md) · [task.md](task.md)

> `spec.md` dice **qué** debe hacer la historia y **cómo se comprueba**. El cómo técnico va en `plan.md` y el trabajo pendiente en `task.md`.

## 1. Contexto y objetivo
Hoy el asistente responde cada pregunta como si fuera la primera. Si el visitante pregunta «¿Dónde queda la Biblioteca Central?» y luego «¿Y a qué hora abre?», la segunda no nombra nada del campus y el asistente contesta «Solo puedo ayudarte con temas de la UNMSM». Esta historia hace que el asistente use los mensajes anteriores de la conversación abierta para entender preguntas de seguimiento, sin guardar la conversación en el servidor.

## 2. Alcance
**Dentro:**
- La web envía con cada pregunta los últimos mensajes de la conversación abierta.
- El asistente usa esos mensajes para entender la pregunta (guardrails, búsqueda y lugares) y para redactar la respuesta.
- El registro de consultas de HU-41 guarda también la pregunta tal como la entendió el asistente, y el panel la muestra.

**Fuera (y dónde se hace):**
- Guardar conversaciones y volver a ellas; botón «Nueva conversación» (HU-07).
- Aceptar preguntas del campus que no usan ninguna palabra del campus, como «¿dónde puedo almorzar?» (otra historia; `../../mejoras-asistente.md`, punto 2). Aquí solo se aceptan las que lo son gracias a la conversación.
- Mostrar la respuesta mientras se genera (streaming) (`../../mejoras-asistente.md`, punto 5).
- Móvil (HU-21).

## 3. Requisitos

### Web
| ID | Requisito |
|---|---|
| RF-42.1 | Cuando el visitante envía una pregunta, la web debe enviar junto con ella los últimos mensajes de la conversación abierta, hasta 6 (3 preguntas y sus respuestas), en orden y con su rol (visitante o asistente). La primera pregunta de una conversación se envía sin mensajes anteriores. |
| RF-42.2 | Los mensajes de error y los reintentos no deben enviarse como parte de la conversación. Al reintentar tras un error, se envían los mismos mensajes anteriores que en el primer intento. |
| RF-42.3 | Al recargar la página la conversación empieza de cero: no se guarda en el navegador ni en el servidor. |

### Asistente
| ID | Requisito |
|---|---|
| RF-42.4 | Cuando una pregunta depende de la conversación (no dice de qué lugar o tema habla), el asistente debe entenderla con los mensajes anteriores: «¿y a qué hora abre?» después de hablar de la Biblioteca Central se entiende como el horario de la Biblioteca Central. |
| RF-42.5 | Una pregunta de seguimiento sobre un tema del campus no debe rechazarse como fuera de tema. Los guardrails evalúan la pregunta ya entendida, no el texto suelto. |
| RF-42.6 | Cuando la pregunta es completa por sí misma, se responde igual que hoy. Si cambia de tema, la respuesta no mezcla el tema anterior ni muestra tarjetas de los lugares anteriores. |
| RF-42.7 | Las tarjetas de lugar de una respuesta de seguimiento deben ser las del lugar del que se habla: tras la Biblioteca Central, «¿y a qué hora abre?» muestra la tarjeta de la Biblioteca Central. |
| RF-42.8 | La respuesta se redacta con los mensajes anteriores como contexto, pero solo con información del corpus, igual que hoy: los mensajes anteriores sirven para entender la pregunta, no son fuente de datos. |
| RF-42.9 | Si falla el paso de entender la pregunta con la conversación (por ejemplo, el proveedor de IA da error), el asistente debe responder la pregunta tal como llegó, sin mostrar error. |
| RF-42.10 | Cuando el asistente funciona sin proveedor de IA (modo de pruebas), también debe entender la pregunta de seguimiento más sencilla: una pregunta que no nombra un lugar hereda el último lugar de la conversación. |
| RF-42.11 | Si «¿cómo llego?» es una pregunta de seguimiento, la respuesta debe indicar la ruta al lugar del que se habla, igual que si se hubiera nombrado. |

### Contrato y límites
| ID | Requisito |
|---|---|
| RF-42.12 | Los mensajes anteriores son opcionales: una petición sin ellos se responde igual que hoy. |
| RF-42.13 | El backend debe rechazar con 422 más de 6 mensajes anteriores, un rol desconocido o un mensaje de más de 2000 caracteres. |
| RF-42.14 | El servidor no debe guardar los mensajes anteriores. El registro de HU-41 guarda la pregunta del visitante y, si cambió, la pregunta tal como la entendió el asistente, con el mismo enmascarado de datos personales (RF-41.30) y la misma retención (RF-41.10). |
| RF-42.15 | En el panel de estadísticas, las «Preguntas sin respuesta» deben mostrar la pregunta entendida junto a la original cuando son distintas, para que «¿y eso?» no quede sin contexto. |

## 4. Escenarios de aceptación
**Escenario 1: horario de seguimiento** (RF-42.1, 42.4, 42.5, 42.7)
- **Dado** la conversación «¿Dónde queda la Biblioteca Central?» y su respuesta
- **Cuando** el visitante pregunta «¿Y a qué hora abre?»
- **Entonces** el asistente responde el horario de la Biblioteca Central y muestra su tarjeta

**Escenario 2: cambio de tema** (RF-42.6)
- **Dado** la misma conversación
- **Cuando** el visitante pregunta «¿Dónde está el Comedor Universitario?»
- **Entonces** responde sobre el comedor y solo muestra la tarjeta del comedor

**Escenario 3: ruta de seguimiento** (RF-42.11)
- **Dado** una conversación sobre el Rectorado
- **Cuando** el visitante pregunta «¿Y cómo llego?»
- **Entonces** la respuesta indica la ruta al Rectorado

**Escenario 4: fuera de tema sigue fuera** (RF-42.5)
- **Dado** una conversación sobre la Biblioteca Central
- **Cuando** el visitante pregunta «¿Quién ganó el partido de ayer?»
- **Entonces** el asistente responde que solo ayuda con temas de la UNMSM

**Escenario 5: recarga** (RF-42.3)
- **Dado** una conversación sobre la Biblioteca Central
- **Cuando** el visitante recarga la página y pregunta «¿Y a qué hora abre?»
- **Entonces** la pregunta se trata como la primera de una conversación nueva

**Escenario 6: falla el proveedor al entender** (RF-42.9)
- **Dado** el proveedor de IA dando error en el paso de entender la pregunta
- **Cuando** el visitante hace una pregunta de seguimiento
- **Entonces** recibe una respuesta a la pregunta tal como la escribió, sin error

**Escenario 7: panel** (RF-42.14, 42.15)
- **Dado** «¿Y el de Letras?» entendido como «horario de la biblioteca de Letras», sin información en el corpus
- **Cuando** el administrador abre «Preguntas sin respuesta»
- **Entonces** ve «¿Y el de Letras?» junto con «horario de la biblioteca de Letras»

## 5. Preguntas abiertas
Resueltas el 2026-11-30: se aceptan las cuatro propuestas.

1. **Cómo se entiende la pregunta.** (a) Reescribirla con el proveedor de IA: es robusto con cualquier tipo de seguimiento, pero gasta una llamada más. (b) Reglas sin IA, como heredar el último lugar: no gasta nada, pero falla con seguimientos que no son de lugar («¿y para posgrado?» tras una pregunta de admisión) y con cambios de tema sin lugar. **Propuesta:** (a), y solo cuando hay mensajes anteriores y la pregunta no nombra un lugar; (b) como respaldo sin IA y ante errores (RF-42.9, 42.10).
2. **Cuántos mensajes anteriores.** **Propuesta:** 6 (3 preguntas y sus respuestas). Basta para seguimientos y acota el costo y el tamaño de la petición.
3. **Guardar la pregunta entendida en el registro.** Hace falta una columna nueva en la tabla de consultas de HU-41. **Propuesta:** sí (RF-42.14, 42.15); sin ella el panel mostraría «¿y a qué hora abre?» sin saber de qué lugar.
4. **Respuestas de error de la conversación.** **Propuesta:** no se envían (RF-42.2). Las respuestas «fuera de tema» y «sin información» sí se envían: son parte de la conversación.

## 6. Historial
- 2026-11-30 · Borrador creado a partir de `../../mejoras-asistente.md`, punto 1.
- 2026-11-30 · Preguntas resueltas (se aceptan las propuestas); spec aprobada.
- 2026-11-30 · Código implementado y probado (backend con integración y web). Pendiente la verificación manual con Gemini real (T14).
- 2026-11-30 · Verificación manual hecha (escenarios 1 a 4 con Gemini real y escenario 7 en el panel). Historia cerrada.
- 2026-11-30 · HU-45 (RF-45.11): la reescritura puede responder `FUERA_DE_TEMA` y el motor declina la pregunta. Antes, «receta de ceviche» tras hablar de cafeterías se completaba con una cafetería y pasaba los guardrails.
