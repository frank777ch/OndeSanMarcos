# HU-46 · «Cómo llegar» desde el asistente

- **Estado:** Aprobada
- **Historia:** ver `../../histories.md#hu-46`
- **Depende de:** HU-05 (asistente), HU-13 (planificador de rutas), HU-15 (mi ubicación) y HU-41 (estadísticas de rutas).
- **Archivos hermanos:** [plan.md](plan.md) · [task.md](task.md)

> `spec.md` dice **qué** debe hacer la historia y **cómo se comprueba**. El cómo técnico va en `plan.md` y el trabajo pendiente en `task.md`.

## 1. Contexto y objetivo
Ante «¿Cómo llego al comedor?», el asistente responde «Te guío a Comedor Universitario: trazo la ruta en el mapa.», pero la web no hace nada con eso: solo muestra «Ver en el mapa». Además, en «quiero ir desde la biblioteca hasta el comedor», el asistente toma como destino la biblioteca, porque no distingue origen de destino. Esta historia conecta el chat con el planificador de rutas: la tarjeta del destino ofrece «Cómo llegar» y abre el diálogo de ruta ya rellenado. Si el visitante está fuera del campus, la ruta parte de la puerta más cercana.

## 2. Alcance
**Dentro:**
- Distinguir origen y destino en la pregunta.
- Botón «Cómo llegar» en la tarjeta del destino, solo en preguntas para ir a un lugar.
- Abrir el diálogo de ruta con destino y, si lo hay, origen.
- Fuera del campus: partir de la puerta más cercana a la ubicación.
- Contar en las estadísticas las rutas pedidas desde el chat.

**Fuera (y dónde se hace):**
- Indicaciones por calles de la ciudad hasta la puerta: no hay datos de calles.
- Dibujar la ruta sin pasar por el diálogo: se descarta (pregunta abierta 2).
- Marcadores de origen y destino, tiempo a pie y tarjeta de la ruta (HU-14).
- Guía paso a paso (HU-16).

## 3. Requisitos
### Qué pide la pregunta
| ID | Requisito |
|---|---|
| RF-46.1 | Una pregunta para ir a un lugar («cómo llego», «ir a», «llévame», «ruta», «camino a»…) se responde como hoy y además marca la ruta. Una pregunta *por* un lugar («¿dónde está…?», «horario de…», «¿dónde puedo comer?») no la marca: sus tarjetas solo llevan «Ver en el mapa», como hoy. |
| RF-46.2 | Si la pregunta nombra un origen y un destino («desde X hasta Y», «de X a Y», «del X al Y», «desde X a Y»), el destino es el lugar que va tras «a/al/hasta/hacia» y el origen el que va tras «desde/de/del». La respuesta envía los dos. |
| RF-46.3 | Si la pregunta nombra un solo lugar, ese es el destino y no hay origen. |
| RF-46.4 | La invitación del final de la respuesta nombra lo que pasará: «Toca "Cómo llegar" para ver la ruta a Comedor Universitario.» (o «…desde Biblioteca Central hasta Comedor Universitario»). Ya no dice «trazo la ruta», porque la ruta no se traza sola. |
| RF-46.5 | Si origen y destino son el mismo lugar, no se marca ruta. |

### En el chat
| ID | Requisito |
|---|---|
| RF-46.6 | La tarjeta del destino muestra «Cómo llegar» como botón principal y conserva «Ver en el mapa». Las demás tarjetas no cambian. |
| RF-46.7 | Tocar «Cómo llegar» lleva al mapa y abre el diálogo de ruta con el destino puesto. |
| RF-46.8 | Con origen en la pregunta, el diálogo se abre con origen y destino, y la ruta se calcula sola; queda pulsar «Iniciar ruta». |
| RF-46.9 | Sin origen: si el permiso de ubicación ya está concedido, el origen es «Mi ubicación»; si no, el origen queda vacío y el foco va a ese campo. Nunca se pide el permiso solo por abrir el diálogo. |
| RF-46.10 | Si la conversación tiene varias respuestas con ruta, cada «Cómo llegar» abre la suya. |

### Fuera del campus
| ID | Requisito |
|---|---|
| RF-46.11 | Cuando el origen es «Mi ubicación» y está a más de 150 m de los caminos del campus, la ruta parte de la puerta del campus más cercana a esa ubicación (en línea recta), en lugar de avisar «Estás muy lejos de los caminos del campus». |
| RF-46.12 | En ese caso, el diálogo lo dice: «Estás fuera del campus. La ruta empieza en la Puerta 3, la más cercana a ti.» El campo de origen muestra la puerta. |
| RF-46.13 | Aplica también al planificador abierto desde el mapa, no solo desde el chat: el comportamiento de «Mi ubicación» es el mismo en toda la app. |
| RF-46.14 | Si el origen elegido es un lugar (no «Mi ubicación») y está lejos de los caminos, el aviso de hoy no cambia. |

### Estadísticas
| ID | Requisito |
|---|---|
| RF-46.15 | Una ruta iniciada desde un diálogo abierto por el chat se registra con origen `chat`; el panel la muestra junto a «planificador» y «ficha». |

## 4. Escenarios de aceptación
**Escenario 1: cómo llego** (RF-46.1, 46.3, 46.6, 46.7, 46.9)
- **Dado** el permiso de ubicación concedido y el visitante dentro del campus
- **Cuando** pregunta «¿Cómo llego al comedor?» y toca «Cómo llegar»
- **Entonces** va al mapa con el diálogo abierto: origen «Mi ubicación», destino «Comedor Universitario» y la ruta calculada

**Escenario 2: desde … hasta …** (RF-46.2, 46.4, 46.8)
- **Cuando** pregunta «Quiero ir desde la biblioteca central hasta el comedor» y toca «Cómo llegar»
- **Entonces** el diálogo se abre con origen «Biblioteca Central» y destino «Comedor Universitario», y la ruta ya calculada

**Escenario 3: pregunta por un lugar** (RF-46.1)
- **Cuando** pregunta «¿Dónde puedo comer?»
- **Entonces** las tarjetas solo tienen «Ver en el mapa», como hoy

**Escenario 4: sin permiso** (RF-46.9)
- **Dado** el permiso de ubicación sin decidir o denegado
- **Cuando** toca «Cómo llegar» en «¿Cómo llego al comedor?»
- **Entonces** el diálogo se abre con el destino y el origen vacío y enfocado, sin pedir el permiso

**Escenario 5: fuera del campus** (RF-46.11, 46.12, 46.13)
- **Dado** el visitante a 2 km del campus, con permiso
- **Cuando** elige «Mi ubicación» como origen (desde el chat o desde el mapa)
- **Entonces** la ruta parte de la puerta más cercana y el diálogo lo explica

**Escenario 6: estadísticas** (RF-46.15)
- **Cuando** inicia una ruta abierta desde el chat
- **Entonces** el panel la cuenta con origen «chat»

## 5. Preguntas abiertas
Resueltas el 2026-11-30: se aceptan las cinco propuestas.

1. **Cómo se reconoce el origen.** **Propuesta:** en el backend, por la posición de cada lugar en la pregunta respecto a «desde/de/del» y «a/al/hasta/hacia», sin IA. Con conversación (HU-42) se usa la pregunta entendida. Si hay dudas (dos lugares sin esas palabras), el primero que va tras «a/al/hasta/hacia» es el destino; si no hay ninguno, el primero nombrado, como hoy.
2. **Abrir el diálogo o dibujar directamente.** **Propuesta:** siempre el diálogo (lo conversado): muestra la distancia, permite corregir el origen y es el mismo flujo que el del mapa.
3. **Fuera del campus en todo el planificador.** **Propuesta:** sí (RF-46.13). Si solo cambiara desde el chat, «Mi ubicación» haría cosas distintas según desde dónde se abra el diálogo.
4. **Qué puerta.** **Propuesta:** la más cercana en línea recta a la ubicación, entre las 8 puertas de la semilla (`puerta-1` a `puerta-8`). Elegir por distancia a pie no es posible sin calles de la ciudad.
5. **Respuesta en el chat.** **Propuesta:** la invitación cambia a «Toca "Cómo llegar"…» (RF-46.4). La parte que redacta la IA no cambia.

## 6. Historial
- 2026-11-30 · Borrador creado a partir de `../../mejoras-asistente.md`, punto 4, ampliado con «desde … hasta …» y la salida por la puerta más cercana.
- 2026-11-30 · Preguntas resueltas (se aceptan las propuestas); spec aprobada.
- 2026-11-30 · Implementada en código; pendiente la prueba manual (T9).
