# HU-43 · Respuestas del asistente mientras se escriben

- **Estado:** Implementada
- **Historia:** ver `../../histories.md#hu-43`
- **Depende de:** HU-05 (asistente) y HU-42 (preguntas de seguimiento). Se relaciona con HU-41: el registro de consultas.
- **Archivos hermanos:** [plan.md](plan.md) · [task.md](task.md)

> `spec.md` dice **qué** debe hacer la historia y **cómo se comprueba**. El cómo técnico va en `plan.md` y el trabajo pendiente en `task.md`.

## 1. Contexto y objetivo
Hoy la web espera la respuesta completa del asistente antes de mostrar nada. Con el proveedor real eso tarda entre 1 y 4 s, más en las preguntas de seguimiento, que hacen una llamada previa (HU-42). Mientras tanto solo se ve el indicador «escribiendo…». Esta historia muestra el texto de la respuesta a medida que se genera, para que el visitante empiece a leer cuanto antes.

## 2. Alcance
**Dentro:**
- Respuesta del asistente enviada por partes desde el backend y mostrada por partes en el chat.
- Tarjetas de lugar al terminar la respuesta.
- Comportamiento ante cortes a mitad de la respuesta.
- El mismo comportamiento en el modo de demostración de la web (sin backend).

**Fuera (y dónde se hace):**
- Botón para detener una respuesta en curso (posible historia futura).
- Trazar la ruta desde el chat (HU-14; `../../mejoras-asistente.md`, punto 4).
- Móvil (HU-21).

## 3. Requisitos

### Respuesta por partes
| ID | Requisito |
|---|---|
| RF-43.1 | Cuando el asistente redacta la respuesta con el proveedor de IA, la web debe mostrar el texto a medida que llega, sin esperar a que termine. |
| RF-43.2 | El indicador «escribiendo…» debe verse hasta que llega el primer texto; desde ahí lo reemplaza el mensaje que se va escribiendo. |
| RF-43.3 | Las tarjetas de lugar deben aparecer cuando termina la respuesta, con los mismos lugares que hoy (RF-05.18, RF-42.7). |
| RF-43.4 | Las respuestas que no redacta el proveedor de IA (fuera de tema, sin información, modo sin IA) deben llegar en una sola parte, con el mismo texto que hoy. |
| RF-43.5 | El texto final debe ser idéntico al que daría la respuesta completa de hoy, incluida la invitación a ver el mapa o la ruta. |
| RF-43.6 | Mientras se escribe la respuesta no se puede enviar otra pregunta (igual que RF-05.4). |
| RF-43.16 | El texto recibido debe mostrarse a ritmo constante (unos 70 caracteres por segundo), aunque llegue en trozos grandes, sin ir más de 1,5 s por detrás de lo recibido. Las tarjetas y el fin de la respuesta esperan a que se haya mostrado todo. Con «reducir movimiento» del sistema, el texto se muestra al llegar. |

### Lectura y desplazamiento
| ID | Requisito |
|---|---|
| RF-43.7 | Si el visitante está al final de la conversación, la lista debe seguir el texto a medida que crece. Si subió a releer, no debe moverlo y se ofrece «Ir al último mensaje» (como RF-05.13 y RF-05.14). |
| RF-43.8 | Los lectores de pantalla deben anunciar la respuesta una sola vez y completa, no cada parte. |

### Errores
| ID | Requisito |
|---|---|
| RF-43.9 | Si falla antes de llegar el primer texto, el chat debe comportarse como hoy: mensaje de error legible y «Reintentar». |
| RF-43.10 | Si la respuesta se corta a mitad (red, error del proveedor), debe quedar visible el texto recibido, marcado como incompleto, con el mensaje «La respuesta se cortó» y «Reintentar». Reintentar reemplaza la respuesta incompleta, no añade otra. |
| RF-43.11 | Una respuesta incompleta no debe enviarse como parte de la conversación en las preguntas siguientes (RF-42.2). |
| RF-43.12 | Si no llega ningún texto nuevo durante 30 s, la respuesta se trata como cortada (RF-43.9 o RF-43.10). |

### Backend y registro
| ID | Requisito |
|---|---|
| RF-43.13 | El endpoint actual de respuesta completa debe seguir funcionando igual; la respuesta por partes es un endpoint aparte con el mismo cuerpo de petición (consulta e historial, HU-42) y los mismos límites. |
| RF-43.14 | El registro de HU-41 debe guardar cada consulta por partes igual que hoy: resultado, lugares, ruta, pregunta entendida y tiempo total. Una respuesta cortada por un error del proveedor se registra como `error`. |
| RF-43.15 | Si el backend no puede responder (sin base de conocimiento, proveedor no configurado), debe dar el mismo error que hoy antes de empezar a enviar partes. |

## 4. Escenarios de aceptación
**Escenario 1: respuesta por partes** (RF-43.1, 43.2, 43.3)
- **Dado** el asistente con el proveedor real
- **Cuando** el visitante pregunta «¿Dónde queda la Biblioteca Central?»
- **Entonces** ve «escribiendo…», luego el texto apareciendo antes de estar completo y, al terminar, la tarjeta de la Biblioteca Central

**Escenario 2: fuera de tema** (RF-43.4)
- **Cuando** el visitante pregunta «receta de ceviche»
- **Entonces** recibe de una vez el mismo mensaje que hoy

**Escenario 3: corte a mitad** (RF-43.10, 43.11)
- **Dado** una respuesta que se corta tras el primer texto
- **Cuando** el visitante ve el error y pulsa «Reintentar»
- **Entonces** la respuesta incompleta se reemplaza por la nueva, y la conversación que se envía después no incluye la incompleta

**Escenario 4: releer mientras escribe** (RF-43.7)
- **Dado** una respuesta larga escribiéndose
- **Cuando** el visitante sube a releer
- **Entonces** la lista no lo baja y aparece «Ir al último mensaje»

**Escenario 5: modo demostración** (RF-43.1)
- **Dado** la web con `VITE_USE_MOCK_CHAT=true`
- **Cuando** el visitante pregunta por un lugar
- **Entonces** el texto también aparece por partes

## 5. Preguntas abiertas
Resueltas el 2026-11-30: se aceptan las cinco propuestas.

1. **Tarjetas de lugar: ¿al principio o al final?** El backend las conoce antes de redactar. Al principio se ven antes, pero quedan debajo de un texto que crece y se desplazan. **Propuesta:** al final (RF-43.3).
2. **Respuesta cortada: ¿se conserva el texto parcial?** **Propuesta:** sí, marcado como incompleto y con «Reintentar» (RF-43.10). Borrarlo haría perder lo que ya se leyó.
3. **Botón «Detener».** **Propuesta:** fuera de esta historia; es poco útil con respuestas de pocos segundos.
4. **Registro de latencia.** Se podría guardar también el tiempo hasta el primer texto, que es lo que nota el visitante. **Propuesta:** no por ahora; se mantiene el tiempo total (RF-43.14).
5. **Endpoint de respuesta completa.** **Propuesta:** se mantiene (RF-43.13). Lo usan las pruebas y sirve de respaldo, y quitarlo no ahorra nada.

## 6. Historial
- 2026-11-30 · Borrador creado a partir de `../../mejoras-asistente.md`, punto 5.
- 2026-11-30 · Preguntas resueltas (se aceptan las propuestas); spec aprobada.
- 2026-11-30 · Código implementado y probado (backend y web). Pendiente la verificación manual con Gemini real (T11).
- 2026-11-30 · Se añade RF-43.16: Gemini envía trozos grandes y muy seguidos y la respuesta aparecía casi de golpe; el texto se muestra a ritmo constante.
- 2026-11-30 · Verificación manual hecha con Gemini real. Historia cerrada.
