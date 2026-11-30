# HU-06 · Plan técnico

- **Spec:** [spec.md](spec.md)
- **Estado:** Aprobado

> `plan.md` dice **cómo** se construye lo que pide `spec.md`: diseño, archivos y decisiones. No repite los requisitos; los referencia por ID.

## 1. Enfoque
Solo web, sin cambios en el backend. Un componente `SuggestedQuestions` encima de la caja de texto, dentro del mismo contenedor centrado (`max-w-3xl`), para que las 3 columnas queden alineadas con ella. Se muestra mientras `messages` está vacío y llama a `send` del store, igual que la caja de texto.

## 2. Datos
- **`web/src/features/chat/suggestions.ts`:**
  - `SUGGESTIONS: readonly string[]`: 9 preguntas de hasta 30 caracteres (RF-06.5). Todas pasan los guardrails por palabras o por búsqueda y nombran un lugar de la semilla, comprobado con el backend en modo mock:

    | Pregunta | Lugar |
    |---|---|
    | ¿Dónde está el comedor? | Comedor Universitario |
    | Horario de la biblioteca | Biblioteca Central |
    | ¿Cómo llego a la Clínica? | Clínica Universitaria |
    | ¿Dónde puedo almorzar? | Comedor y cafeterías (HU-45, probada a mano) |
    | ¿Dónde queda el estadio? | Estadio |
    | ¿Cómo llego al gimnasio? | Gimnasio |
    | ¿Dónde está Derecho? | Facultad de Derecho |
    | ¿Dónde queda Sistemas? | FISI |
    | Horario del gimnasio | Gimnasio |

  - `pickSuggestions(list, count = 3, random = Math.random): string[]`: 3 distintas al azar (Fisher-Yates parcial). `random` se inyecta para los tests.
- **Cuándo se eligen:** una vez al montar el componente (`useState(() => pickSuggestions(...))`). Como se desmonta cuando empieza la conversación y se vuelve a montar con un chat vacío, cada chat nuevo tiene su propia elección. No cambian mientras están en pantalla.

## 3. Archivos
| Ruta | Qué hace | Cubre |
|---|---|---|
| `web/src/features/chat/suggestions.ts` (nuevo) | Lista y `pickSuggestions` | RF-06.5 |
| `web/src/features/chat/components/SuggestedQuestions.tsx` (nuevo) | Grupo de 3 botones en grilla de 3 columnas; envía al tocar; deshabilitado mientras se envía | RF-06.1–06.3, 06.6–06.8 |
| `web/src/features/chat/components/ChatInput.tsx` | Muestra `SuggestedQuestions` encima de la caja cuando no hay mensajes | RF-06.1, 06.4 |
| Tests: `suggestions.test.ts`, `SuggestedQuestions.test.tsx`, `ChatInput.test.tsx` | Ver §6 | — |
| `web/README.md` (si describe el chat) | Mencionar las sugerencias | — |

## 4. Detalle
- **Marcado:**
  ```
  <div role="group" aria-label="Preguntas sugeridas" class="mb-2 grid grid-cols-3 gap-2">
    <button type="button" class="min-h-11 rounded-lg border border-border bg-bg px-2 py-2
      text-[0.8125rem] md:text-sm leading-snug text-center text-balance [overflow-wrap:anywhere]
      shadow-sm hover:bg-surface focus-visible:outline-2 focus-visible:outline-primary
      disabled:opacity-60">¿Dónde está el comedor?</button>
    …
  </div>
  ```
  - `grid-cols-3` en todos los anchos, con columnas del mismo ancho y `min-w-0` implícito en la grilla. El texto se parte en líneas y nunca se corta (RF-06.2).
  - `min-h-11` (44 px) para el área táctil (RF-06.7). Los botones de una fila se estiran a la altura del más alto, así que quedan parejos.
  - Tokens existentes (`border-border`, `bg-bg`, `bg-surface`, `text-…`) para los temas claro y oscuro (RF-06.8), con el mismo radio y la misma sombra que las tarjetas de lugar.
- **Enviar:** `onClick={() => void send(q)}`. `send` ya ignora pedidos mientras hay una consulta en curso; además los botones se deshabilitan con `status === 'sending'` (RF-06.6).
- **Desaparecer:** `ChatInput` lee `messages.length === 0`. Al enviar, el store añade el mensaje del usuario y el grupo se desmonta (RF-06.4).
- **Bienvenida:** `ChatWelcome` no cambia. Las sugerencias quedan abajo, junto al pulgar en móvil.

## 5. Decisiones
| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| Dentro de `ChatInput`, encima de la caja | En `ChatWelcome`, en el centro | Lo pediste encima de la caja; además comparten ancho y alineación |
| Lista fija en la web | Endpoint con las frecuentes del panel | Fuera de alcance (spec §2); sin backend nuevo |
| Elegir al montar | Elegir en cada render o en el store | Estables mientras se ven y nuevas en cada chat vacío, sin estado global |
| 3 columnas también en móvil, con letra de 13 px | Desplazamiento horizontal en móvil | Pediste una columna para cada una; con hasta 30 caracteres caben en 3 líneas |

## 6. Estrategia de pruebas
| Requisito | Test |
|---|---|
| RF-06.5 | `suggestions.test.ts` › 9 preguntas, todas de hasta 30 caracteres y sin repetidas; `pickSuggestions` devuelve 3 distintas de la lista; con un `random` fijo el resultado es determinista |
| RF-06.1, 06.2 | `SuggestedQuestions.test.tsx` › 3 botones en un grupo «Preguntas sugeridas» con clase `grid-cols-3` |
| RF-06.3 | `SuggestedQuestions.test.tsx` › al hacer clic se llama a `send` con el texto |
| RF-06.6 | `SuggestedQuestions.test.tsx` › con `status: 'sending'` los botones están deshabilitados |
| RF-06.4 | `ChatInput.test.tsx` › con el chat vacío se ven las sugerencias; con un mensaje, no |
| RF-06.7 | `SuggestedQuestions.test.tsx` › son `button` con nombre accesible y `min-h-11` |

**A mano:** en 360 px y en escritorio, con tema claro y oscuro (escenarios 1 a 5).

## 7. Riesgos
- **Una sugerencia que deja de responderse** si se despublica su lugar. La lista es corta y está en un archivo; se revisa al cambiar los lugares de la semilla.
- **Pantallas muy estrechas (< 340 px):** alguna pregunta podría ocupar 4 líneas. Se acepta; no se corta.

## 8. Historial
- 2026-11-30 · Plan creado.
- 2026-11-30 · T1 a T4 hechos, sin cambios respecto al plan.
