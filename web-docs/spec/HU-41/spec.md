# HU-41 · Panel de estadísticas de uso

- **Estado:** Implementada
- **Historia:** ver `../../histories.md#hu-41`
- **Depende de:** HU-05 (asistente), HU-12 (ficha de lugar), HU-13 (rutas), HU-26 (login en la web) y HU-32/HU-33 (eventos, solo para sus métricas; no bloquean la historia).
- **Archivos hermanos:** plan.md y task.md (se crean al aprobar la spec).

## 1. Contexto y objetivo
Hoy no se guarda nada de cómo se usa la web: no sabemos qué lugares se miran, qué rutas se piden ni qué preguntas no sabe responder el asistente. Esta historia registra el uso de forma anónima y lo muestra en una pestaña «Estadísticas» del panel de administración. Con eso se puede saber qué falta en el corpus, qué lugares destacar y cuándo hay más demanda.

## 2. Alcance
**Dentro:**
- Registro anónimo de eventos de uso de la web y de cada consulta al asistente.
- API protegida que devuelve las métricas agregadas por rango de fechas.
- Pestaña «Estadísticas» en `/admin` con KPIs, gráficos, rankings y listas de huecos (preguntas sin respuesta y búsquedas sin resultado).
- Script de datos simulados para desarrollo y presentación.

**Fuera (y dónde se hace):**
- Analítica de terceros (Google Analytics, Plausible…): no se usa.
- Seguir a una persona o una sesión entre días: no se hace.
- Predicción de la demanda (analítica predictiva): posible historia futura, cuando haya histórico suficiente.
- Exportar a CSV o PDF; métricas en tiempo real; alertas (posible historia futura).
- Valorar las respuestas del asistente (👍/👎) como KPI de satisfacción (posible historia futura).
- Marcar una pregunta como «resuelta» o editar el corpus desde el panel (posible historia futura).
- Móvil (HU-21).

## 3. Requisitos

### Registro de uso
| ID | Requisito |
|---|---|
| RF-41.1 | Cuando el visitante abre la ficha de un lugar, la web debe registrar `place_view` con el lugar y el origen (`map`, `search`, `chat`, `event`, `route`). |
| RF-41.2 | Cuando el visitante busca un lugar y deja de escribir o elige un resultado, la web debe registrar `search` con el texto normalizado, el número de resultados y el lugar elegido (si hubo). No se registra cada tecla. |
| RF-41.3 | Cuando se calcula una ruta, la web debe registrar `route_request` con el destino, el tipo de origen (`my_location` o lugar) y de dónde se pidió (`planner` o `place_card`). Las rutas que pide el asistente las registra el backend (RF-41.6). |
| RF-41.4 | Cuando la ficha de un lugar muestra sus próximos eventos, la web debe registrar `event_view` una vez por evento y por apertura de la ficha. Si HU-33 crea una ficha propia de evento, abrirla también lo registra. |
| RF-41.5 | Cuando se carga la web, debe registrar `visit`. Para contar visitas se usa un identificador aleatorio que vive solo mientras la pestaña está abierta; no se guarda en cookies ni sobrevive al cerrarla. |
| RF-41.6 | Cuando el asistente responde, el backend debe registrar la consulta con su texto, el resultado (`answered`, `no_info`, `out_of_scope`, `error`), los lugares devueltos, si trazó ruta y el tiempo de respuesta en ms. Lo registra el backend, no la web. |
| RF-41.7 | El endpoint público de registro solo debe aceptar los tipos de evento de esta tabla y sus campos; cualquier otro dato se rechaza con 422. Debe admitir varios eventos en una sola petición y tener límite de peticiones por cliente. |
| RF-41.8 | No se debe guardar la IP, el user agent completo ni ningún dato que identifique a la persona. Las fechas se guardan en UTC y se muestran en hora de Lima. |
| RF-41.9 | Si el registro falla (backend caído, 429, error), la web pública debe seguir funcionando igual, sin mostrar errores al visitante. Una consulta al asistente no debe fallar ni tardar más porque falle su registro. |
| RF-41.10 | Las consultas al asistente y los textos de búsqueda se deben borrar pasados 90 días; los conteos agregados se conservan. |
| RF-41.30 | Antes de guardar el texto de una consulta o búsqueda, el sistema debe enmascarar correos electrónicos y secuencias de 7 o más dígitos (DNI, teléfonos, códigos de alumno) reemplazándolos por `[correo]` y `[número]`. |

### API de estadísticas
| ID | Requisito |
|---|---|
| RF-41.11 | Los endpoints de estadísticas deben exigir sesión de administrador (401 sin token válido). |
| RF-41.12 | Deben aceptar un rango `from`–`to` (por defecto los últimos 30 días, máximo 365) y devolver las métricas de RF-41.13 a RF-41.20 calculadas solo dentro de ese rango. |
| RF-41.13 | **KPIs:** visitas, consultas al asistente, % de consultas sin respuesta (`no_info` + `out_of_scope` + `error` sobre el total, con el desglose), rutas calculadas, fichas de lugar abiertas y % de búsquedas sin resultado. Cada KPI con su variación frente al periodo anterior de igual duración. |
| RF-41.14 | **Serie diaria** de visitas, consultas y rutas. |
| RF-41.15 | **Actividad por día de la semana y hora** (matriz 7 × 24) de visitas y consultas. |
| RF-41.16 | **Top 10 de lugares más vistos**, con cuántas veces se abrieron por cada origen (mapa, búsqueda, asistente…). |
| RF-41.17 | **Top 10 de destinos de ruta**, sumando las rutas calculadas en la web y las que trazó el asistente, con el reparto por dónde se pidieron (planificador, ficha, asistente) y por tipo de origen (mi ubicación o lugar). |
| RF-41.18 | **Top 10 de lugares que menciona el asistente** en sus respuestas y los lugares publicados que **nunca** aparecieron en una respuesta del periodo. |
| RF-41.19 | **Top 10 de eventos más vistos** del periodo. |
| RF-41.20 | **Huecos:** las preguntas sin respuesta más frecuentes (agrupadas por texto normalizado, con su resultado y la última fecha) y las búsquedas sin resultado más frecuentes. |
| RF-41.21 | Si la base no responde, 503 con un mensaje claro. Deben aparecer en `/docs`. |

### Pantalla
| ID | Requisito |
|---|---|
| RF-41.22 | El menú de `/admin` debe tener una pestaña «Estadísticas» (`/admin/estadisticas`). |
| RF-41.23 | La pantalla debe tener un selector de rango (7, 30 o 90 días) que recarga todos los bloques. |
| RF-41.24 | Debe mostrar en la parte superior una fila de KPIs (RF-41.13) con su variación en verde o rojo según si mejora o empeora (el % sin respuesta mejora cuando baja). |
| RF-41.25 | Debe mostrar un gráfico de líneas con la serie diaria (RF-41.14). |
| RF-41.26 | Debe mostrar un mapa de calor de día × hora (RF-41.15). |
| RF-41.27 | Debe mostrar los rankings de RF-41.16 a RF-41.19 como barras horizontales con el número a la vista; hacer clic en un lugar abre su edición en «Lugares». |
| RF-41.28 | Debe mostrar las listas de huecos (RF-41.20) como tablas con la pregunta o la búsqueda, cuántas veces ocurrió, el resultado y la última fecha. |
| RF-41.29 | Cada bloque debe tener sus estados de carga, error y «sin datos en este periodo» sin romper los demás. |

### Datos de demostración
| ID | Requisito |
|---|---|
| RF-41.31 | Debe existir un comando de desarrollo que llene el registro de uso con datos simulados verosímiles (varias semanas, con más actividad entre semana y en horario de clases, sobre los lugares y eventos reales de la base), marcados como simulados para poder borrarlos con el mismo comando. |
| RF-41.32 | El comando debe negarse a correr fuera del entorno de desarrollo, salvo que se pida de forma explícita para una prueba de despliegue: un comando del despliegue que pide confirmación antes de cargar los datos. |

## 4. Escenarios de aceptación
**Escenario 1: un lugar visto** (RF-41.1, 41.16)
- **Dado** el panel con el rango «7 días»
- **Cuando** un visitante busca «biblioteca» y abre la Biblioteca Central
- **Entonces** al recargar el panel, la Biblioteca Central sube en «Lugares más vistos» con origen «búsqueda»

**Escenario 2: pregunta sin respuesta** (RF-41.6, 41.13, 41.20)
- **Dado** el asistente con datos reales
- **Cuando** alguien pregunta «¿cuánto cuesta un taxi a Miraflores?»
- **Entonces** cuenta como `out_of_scope` en el % sin respuesta y aparece en la lista de huecos

**Escenario 3: ruta pedida desde el chat** (RF-41.3, 41.17)
- **Cuando** alguien pregunta «¿cómo llego al comedor?» y se traza la ruta
- **Entonces** la consulta cuenta como `answered` con ruta y el Comedor suma como destino de ruta pedido desde el asistente

**Escenario 4: lugar que el asistente nunca menciona** (RF-41.18)
- **Dado** un lugar publicado sin texto en el corpus
- **Entonces** aparece en «Nunca mencionados por el asistente»

**Escenario 5: registro caído** (RF-41.9)
- **Dado** el endpoint de registro respondiendo 500
- **Cuando** un visitante usa el mapa y el asistente
- **Entonces** todo funciona igual y no ve ningún error

**Escenario 6: acceso** (RF-41.11)
- **Cuando** se pide la API de estadísticas sin token
- **Entonces** responde 401

**Escenario 7: datos personales** (RF-41.30)
- **Cuando** alguien pregunta «mi DNI es 70123456, ¿dónde tramito el carné?»
- **Entonces** la pregunta se guarda como «mi DNI es [número], ¿dónde tramito el carné?»

**Escenario 8: demostración** (RF-41.31)
- **Dado** una base de desarrollo sin uso real
- **Cuando** se corre el comando de datos simulados
- **Entonces** todos los bloques del panel muestran datos, y al borrarlos con el mismo comando el panel vuelve a quedar vacío

## 5. Preguntas abiertas
Resueltas el 2026-11-30:
1. **Retención de textos:** 90 días (RF-41.10).
2. **Datos personales:** se enmascaran correos y números largos antes de guardar (RF-41.30).
3. **Visitas:** se cuentan con el identificador por pestaña (RF-41.5); no hay visitas únicas entre días.
4. **Datos de demostración:** sí, con un comando solo para desarrollo (RF-41.31, 41.32).
5. **Eventos:** la historia no espera a HU-32/HU-33; `event_view` se registra donde exista la ficha de evento y, mientras no haya datos, su bloque muestra «sin datos en este periodo».
6. **Satisfacción (👍/👎):** queda fuera; va en otra historia.

## 6. Historial
- 2026-11-30 · Borrador creado.
- 2026-11-30 · Se quita la predicción de consultas; queda fuera de alcance.
- 2026-11-30 · Preguntas resueltas; spec aprobada.
- 2026-11-30 · Ajustes al planificar: no existe una ficha propia de evento (los eventos se ven en la ficha del lugar), así que `event_view` se registra ahí (RF-41.4). La web aún no traza rutas desde el chat, así que las rutas del asistente se cuentan desde el registro del backend (RF-41.3, 41.17, escenario 3).
- 2026-11-30 · Código implementado y probado (backend con integración y web). Pendiente la verificación manual en el navegador (T27).
- 2026-11-30 · Revisión en el navegador: se corrigieron el padding horizontal, un segundo scroll (los textos `sr-only` estiraban el `main` del layout), los saltos al abrir o cerrar la barra lateral (columnas fijas en los KPIs y SVG que escala mientras se mide) y las etiquetas de cambio partidas en los KPIs. Historia cerrada.
- 2026-11-30 · RF-41.32 cambia: el despliegue de prueba también puede tener datos simulados con `./scripts/deploy.sh stats-demo`, que pide confirmación. No se hace con una migración porque se aplicaría en todos los entornos y quedaría en la producción real.
- 2026-11-30 · HU-46: el chat abre el planificador, así que sus rutas se registran como `route_request` con origen `chat`. Ya no se cuentan desde `chat_logs.draw_route` (RF-41.3, 41.17, escenario 3).
- 2026-11-30 · `./scripts/dev.sh db-snapshot` guarda también el uso del panel (`R__usage_snapshot.sql`, con fechas exactas) junto con el catálogo, para replicar la base en un despliegue con imágenes. Solo se cargan en una base con esas tablas vacías.
