# HU-44 · Tarjetas de todos los lugares que nombra la respuesta

- **Estado:** Implementada
- **Historia:** ver `../../histories.md#hu-44`
- **Depende de:** HU-05 (asistente), HU-29 (directorio de lugares) y HU-43 (respuesta por partes: las tarjetas llegan al terminar).
- **Archivos hermanos:** [plan.md](plan.md) · [task.md](task.md)

> `spec.md` dice **qué** debe hacer la historia y **cómo se comprueba**. El cómo técnico va en `plan.md` y el trabajo pendiente en `task.md`.

## 1. Contexto y objetivo
Hoy una respuesta muestra tarjetas de los lugares que nombra la pregunta y del lugar del fragmento más relevante, como mucho uno más. Si el asistente responde «puedes almorzar en el Comedor Universitario o en la Cafetería de Letras», solo aparece una tarjeta y la otra queda sin forma de verla en el mapa. Esta historia saca los lugares del texto que redacta el asistente para mostrar una tarjeta por cada lugar que nombra.

## 2. Alcance
**Dentro:**
- Detectar los lugares publicados que nombra el texto de la respuesta y añadir sus tarjetas.
- Reglas de orden, duplicados, menciones ambiguas y máximo de tarjetas.

**Fuera (y dónde se hace):**
- Lugares que la respuesta menciona sin nombrarlos («el pabellón de al lado», «ahí mismo»).
- Trazar la ruta desde el chat (HU-14; `../../mejoras-asistente.md`, punto 4).
- Móvil (HU-21).

## 3. Requisitos
| ID | Requisito |
|---|---|
| RF-44.1 | Cuando el texto que redacta el asistente nombra lugares publicados del campus (por su nombre, sigla o palabra clave, como palabra completa), la respuesta debe incluir una tarjeta por cada uno. |
| RF-44.2 | Orden: primero los lugares que nombra la pregunta (como hoy), después los que nombra la respuesta en el orden en que aparecen y, al final, el lugar del fragmento más relevante si no salió antes. La ruta («¿cómo llego…?») sigue apuntando al primero. |
| RF-44.3 | Un lugar no se repite aunque se nombre varias veces. |
| RF-44.4 | Una mención cuenta como un solo lugar, el que coincide con el texto más largo: «Cafetería de la Facultad de Ingeniería Civil» es la cafetería, no también la facultad. |
| RF-44.5 | Una mención ambigua (una sigla o palabra que comparten varios lugares, como «FII» para la facultad y su cafetería) no añade tarjeta, salvo que uno de esos lugares ya esté por la pregunta o la búsqueda; en ese caso cuenta como ese. |
| RF-44.6 | Solo cuentan los lugares publicados (RF-29.13). |
| RF-44.7 | Los mensajes fijos del asistente (fuera de tema, sin información) y la invitación final a ver el mapa no deben generar tarjetas, aunque nombren lugares. |
| RF-44.8 | Una respuesta muestra como mucho 6 tarjetas: si hay más, se quedan las 6 primeras según RF-44.2. |
| RF-44.9 | Con varias tarjetas, la invitación final debe estar en plural, como hoy («Toca "Ver en mapa" en cualquiera…»). |
| RF-44.10 | El registro de uso (HU-41) debe guardar todos los lugares de la respuesta. Así el panel cuenta como mencionados por el asistente a todos los que nombró. |
| RF-44.11 | En la respuesta por partes (HU-43), las tarjetas siguen llegando al terminar, ya con todos los lugares. |

## 4. Escenarios de aceptación
**Escenario 1: dos lugares en la respuesta** (RF-44.1, 44.2, 44.9)
- **Dado** una respuesta del asistente que dice «Puedes almorzar en el Comedor Universitario o en la Cafetería de Letras»
- **Entonces** se ven las tarjetas del Comedor Universitario y de la Cafetería de Letras, en ese orden, y la invitación está en plural

**Escenario 2: la pregunta va primero** (RF-44.2)
- **Dado** la pregunta «¿cómo llego al Rectorado?» y una respuesta que dice «El Rectorado está frente a la Biblioteca Central»
- **Entonces** la primera tarjeta es el Rectorado, la ruta va al Rectorado y también se ve la Biblioteca Central

**Escenario 3: mención más larga** (RF-44.4)
- **Dado** una respuesta que nombra la «Cafetería de la Facultad de Ingeniería Civil»
- **Entonces** solo aparece la tarjeta de la cafetería

**Escenario 4: sigla ambigua** (RF-44.5)
- **Dado** una respuesta que dice «la FII» sin otra pista
- **Entonces** no se añade tarjeta por esa mención

**Escenario 5: mensaje fijo** (RF-44.7)
- **Cuando** el asistente responde «No tengo esa información… como el Rectorado, la Biblioteca Central…»
- **Entonces** no se ve ninguna tarjeta

**Escenario 6: muchos lugares** (RF-44.8)
- **Dado** una respuesta que nombra 8 lugares
- **Entonces** se ven las 6 primeras tarjetas

## 5. Preguntas abiertas
Resueltas el 2026-11-30: se aceptan las cuatro propuestas.

1. **Menciones de paso.** «Está frente a la Biblioteca Central» también añade la tarjeta de la Biblioteca Central. **Propuesta:** sí. Si la respuesta lo nombra, al visitante le sirve ubicarlo. Es lo que pediste: todas las tarjetas de los lugares mencionados.
2. **Menciones ambiguas.** **Propuesta:** no se añaden, salvo que la pregunta o la búsqueda ya apunten a uno (RF-44.5). Elegir uno al azar podría llevar al lugar equivocado.
3. **Máximo de tarjetas.** **Propuesta:** 6 (RF-44.8). Cubre listas como «comedores del campus» sin llenar la pantalla.
4. **El lugar del fragmento más relevante** que la respuesta no nombra. **Propuesta:** se mantiene al final, como hoy (RF-44.2), para no perder tarjetas que hoy sí salen.

## 6. Historial
- 2026-11-30 · Borrador creado a partir de `../../mejoras-asistente.md`, punto 10, con el enfoque pedido: los lugares se sacan del texto de la respuesta.
- 2026-11-30 · Preguntas resueltas (se aceptan las propuestas); spec aprobada.
- 2026-11-30 · Código implementado y probado. Pendiente la verificación manual con Gemini real (T6).
- 2026-11-30 · Verificación manual hecha con Gemini real. Historia cerrada.
