# HU-06 · Preguntas sugeridas

- **Estado:** Implementada
- **Historia:** ver `../../histories.md#hu-06`
- **Depende de:** HU-05 (asistente). HU-45 hace que más preguntas naturales se respondan.
- **Archivos hermanos:** [plan.md](plan.md) · [task.md](task.md)

> `spec.md` dice **qué** debe hacer la historia y **cómo se comprueba**. El cómo técnico va en `plan.md` y el trabajo pendiente en `task.md`.

## 1. Contexto y objetivo
Al abrir el asistente, la bienvenida solo dice «¿En qué te ayudo?». El visitante no sabe qué tipo de preguntas entiende ni cómo redactarlas. Esta historia pone hasta tres preguntas de ejemplo encima de la caja de texto; al tocar una, se envía.

## 2. Alcance
**Dentro:**
- Hasta 3 sugerencias encima de la caja de texto, una por columna, en móvil y en escritorio.
- Una lista fija de preguntas que el asistente sabe responder.
- Enviar la pregunta al tocarla.

**Fuera (y dónde se hace):**
- Sugerencias a partir de las preguntas más frecuentes del panel (HU-41): necesitaría un endpoint público y revisar qué se muestra. Queda como mejora futura.
- Sugerencias de seguimiento según la última respuesta.
- Historial de conversaciones (HU-07).

## 3. Requisitos
| ID | Requisito |
|---|---|
| RF-06.1 | Con el chat vacío, encima de la caja de texto se muestran hasta 3 preguntas sugeridas. |
| RF-06.2 | Las sugerencias van en una fila de 3 columnas del mismo ancho, alineadas con la caja de texto, tanto en móvil como en escritorio. El texto se parte en varias líneas si hace falta; no se corta ni se sale de su columna, y no hay desplazamiento horizontal. |
| RF-06.3 | Al tocar una sugerencia, su texto se envía como pregunta, igual que si se escribiera y se pulsara enviar. |
| RF-06.4 | Las sugerencias desaparecen cuando la conversación empieza (al enviar la primera pregunta, sugerida o escrita) y vuelven si la conversación se vacía. |
| RF-06.5 | Las 3 sugerencias salen de una lista fija de preguntas cortas que el asistente responde bien (lugares, horarios, rutas y servicios). |
| RF-06.6 | Mientras se envía una pregunta no se puede tocar otra sugerencia. |
| RF-06.7 | Accesibles: son botones con el texto de la pregunta, se alcanzan con el teclado, el grupo tiene nombre («Preguntas sugeridas») y el foco se ve. El área táctil es de al menos 44 px de alto. |
| RF-06.8 | Respetan los temas claro y oscuro y el estilo de la app (tokens y radios existentes). |

## 4. Escenarios de aceptación
**Escenario 1: chat vacío** (RF-06.1, 06.2)
- **Dado** el asistente sin mensajes
- **Entonces** se ven 3 preguntas en 3 columnas encima de la caja de texto

**Escenario 2: tocar una sugerencia** (RF-06.3, 06.4)
- **Cuando** el visitante toca «¿Dónde está el comedor?»
- **Entonces** la pregunta aparece como suya, se responde, y las sugerencias desaparecen

**Escenario 3: móvil** (RF-06.2, 06.7)
- **Dado** una pantalla de 360 px de ancho
- **Entonces** las 3 columnas caben sin desplazamiento horizontal y cada texto se lee completo

**Escenario 4: escritorio** (RF-06.2)
- **Dado** una pantalla ancha
- **Entonces** las 3 columnas ocupan el ancho de la caja de texto

**Escenario 5: teclado** (RF-06.7)
- **Cuando** se navega con Tab
- **Entonces** cada sugerencia recibe el foco visible y Enter la envía

## 5. Preguntas abiertas
Resueltas el 2026-11-30: se aceptan las cinco propuestas.

1. **De dónde salen.** **Propuesta:** una lista fija en la web de unas 9 preguntas cortas, ya probadas con el asistente. En cada chat nuevo se eligen 3 al azar, para que el visitante descubra más temas sin ocupar más espacio. Alternativa: siempre las mismas 3.
2. **Cuándo se ven.** **Propuesta:** solo con el chat vacío, como dice la historia; después estorban encima de la caja y quitan espacio a la conversación, sobre todo en móvil. Alternativa: dejarlas siempre visibles.
3. **Móvil con 3 columnas.** En 360 px cada columna queda de unos 105 px. **Propuesta:** preguntas de hasta unos 30 caracteres, letra un poco más pequeña en móvil (13 px) y hasta 3 líneas; así caben enteras. Alternativa: en móvil, una fila con desplazamiento horizontal; la descarto porque pediste una columna para cada una.
4. **Tocar = enviar.** **Propuesta:** se envía directamente, como dice la historia. Alternativa: rellenar la caja para editarla antes; añade un paso y en móvil abre el teclado.
5. **Estilo.** **Propuesta:** tarjetas con borde fino, fondo de superficie y la pregunta centrada, como las tarjetas de lugar del chat; sin icono, para que el texto tenga todo el ancho.

## 6. Historial
- 2026-11-30 · Borrador creado a partir de `../../mejoras-asistente.md`, punto 6.
- 2026-11-30 · Preguntas resueltas (se aceptan las propuestas); spec aprobada.
- 2026-11-30 · Implementada en código; pendiente la prueba manual (T5).
- 2026-11-30 · Prueba manual superada. Historia cerrada.
