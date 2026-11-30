# HU-46 · Plan técnico

- **Spec:** [spec.md](spec.md)
- **Estado:** Aprobado

> `plan.md` dice **cómo** se construye lo que pide `spec.md`: diseño, archivos y decisiones. No repite los requisitos; los referencia por ID.

## 1. Enfoque
- **Backend.** Separa el origen del destino por la posición de los lugares en la pregunta y devuelve un campo nuevo, `route: {origin, destination}`, con slugs. Los campos de hoy (`draw_route` y `destination`) se mantienen y apuntan al destino.
- **Web.** La tarjeta del destino suma «Cómo llegar», que abre el diálogo de ruta existente con el origen que corresponda.
- **Planificador.** Si «Mi ubicación» queda fuera del alcance de los caminos, la ruta parte de la puerta más cercana. Este cambio sirve para toda la app.

## 2. Datos y contrato
- **`ChatResponse.route: RouteInfo | None`** (nuevo), con `RouteInfo { origin: str | None; destination: str }`: slugs de lugar, el mismo id que `locations[].id`.
  - Solo existe cuando hay ruta (RF-46.1). `draw_route` sigue siendo `route is not None`, y `destination` (coordenadas) es la del destino.
- **`Prepared`:** `route_origin: CampusPlace | None` y `route_destination: CampusPlace | None` en vez de deducir el destino de `places[0]`.
- **Web:**
  - `ChatResponse.route?: { originId: string | null; destinationId: string } | null` en `features/chat/types`.
  - El mensaje del asistente en el store guarda `route`.
- **Estadísticas:** `RouteSource = 'planner' | 'place_card' | 'chat'`; `RouteRequest.origin: Literal["planner", "place_card", "chat"]`. La columna es texto sin CHECK, así que no hace falta migración.

## 3. Archivos
| Ruta | Qué hace | Cubre |
|---|---|---|
| `backend/app/places/directory.py` | `mention_spans(text) -> list[(start, end, list[CampusPlace])]`; `mentions` pasa a usarla | RF-46.2 |
| `backend/app/rag/intent.py` | `split_route(query, spans) -> (origin, destination)` con las palabras «desde/de/del» y «a/al/hasta/hacia» | RF-46.2, 46.3, 46.5 |
| `backend/app/rag/engine.py` | `prepare` calcula origen y destino de la ruta; `_answer_places` pone el destino primero y luego el origen; `finish` llena `route`; `_compose` con la invitación nueva | RF-46.1–46.5 |
| `backend/app/schemas/chat.py` | `RouteInfo` y `ChatResponse.route` | RF-46.2 |
| `backend/app/schemas/usage.py`, `app/usage/simulate.py` | Origen `chat` | RF-46.15 |
| `web/src/services/api/chatApi.ts`, `features/chat/types` | Leer `route` | RF-46.2 |
| `web/src/features/chat/store/useChatStore.ts` | Guardar `route` en el mensaje | RF-46.10 |
| `web/src/features/chat/components/AssistantMessage.tsx` | Pasar `route` a la tarjeta del destino | RF-46.6 |
| `web/src/features/chat/components/PlaceLinkCard.tsx` | Botón «Cómo llegar» (principal) junto a «Ver en el mapa» | RF-46.6, 46.7 |
| `web/src/features/routing/store/useRouteStore.ts` | `openDialog(dest, source, { originId? })`: origen del chat, «Mi ubicación» si hay permiso o vacío; puerta al estar lejos | RF-46.8, 46.9, 46.11–46.13 |
| `web/src/features/routing/utils/planRoute.ts` | `nearestGate(coords)` y reintento desde la puerta cuando el origen «Mi ubicación» está lejos | RF-46.11, 46.14 |
| `web/src/features/routing/components/RouteResult.tsx` | Aviso «Estás fuera del campus…» | RF-46.12 |
| `web/src/lib/usage/track.ts`, `features/admin/stats/format.ts` | Origen `chat` («Chat») | RF-46.15 |
| READMEs (backend y web) | Ruta desde el chat y salida por la puerta | — |

## 4. Detalle
### Backend: origen y destino
- **`split_route`** recibe la pregunta normalizada y los tramos de lugares en orden:
  1. Para cada tramo mira la palabra anterior (saltando artículos «el/la/los/las»):
     - «desde», «de», «del» → candidato a origen;
     - «a», «al», «hasta», «hacia», «para» → candidato a destino.
  2. Destino: el primer candidato a destino. Si no hay ninguno, el primer lugar nombrado, como hoy (RF-46.3).
  3. Origen: el primer candidato a origen distinto del destino, solo si la pregunta tiene «desde» o un par «de/del … a/al/hasta». Así, «¿cómo llego a la cafetería de la facultad…?» no toma la facultad como origen.
  4. Si origen y destino son el mismo lugar, no hay ruta (RF-46.5).
- **Ambiguas:** una mención con varios lugares (RF-44.5) usa el primero de `question_places`, como hoy.
- **Con conversación (HU-42):** se usa la pregunta entendida.
- **`_compose`:**
  - con origen: «Toca "Cómo llegar" para ver la ruta desde {origen} hasta {destino}.»;
  - sin origen: «Toca "Cómo llegar" para ver la ruta a {destino}.» (RF-46.4).

  Va en un párrafo aparte tras una lista (RF-45.12).

### Web: chat → diálogo
- **`PlaceLinkCard`** recibe `route?: { originId }`. Si lo recibe:
  - muestra «Cómo llegar» con el estilo principal de `Button` y «Ver en el mapa» como secundario;
  - en móvil los dos botones van uno bajo el otro si no caben.
- **Al tocar «Cómo llegar»:**
  1. Resuelve los slugs con `usePlacesStore.bySlug`. Si el origen no se conoce, se trata como «sin origen».
  2. Llama a `useRouteStore.openDialog(destId, 'chat', { originId })` y navega a `/mapa`.
  3. `CampusMap` ya monta `RouteDialog` con `open` del store, así que el diálogo aparece al llegar.
- **`openDialog` con `source === 'chat'`** reemplaza el origen anterior (al abrirse desde el mapa, en cambio, se conserva, RF-13.6):
  - con `originId`: `setOrigin({ kind: 'place', placeId })` (RF-46.8);
  - sin `originId` y con `permission === 'granted'`: `chooseMyLocation()` (RF-46.9);
  - si no: `setOrigin(null)`. `RouteDialog` ya enfoca el primer campo vacío (RF-13.4) y nunca pide el permiso.

### Planificador: salida por la puerta
- **`planRoute`:** si `origin.kind === 'my-location'` y el camino más cercano está a más de 150 m, se busca la puerta más cercana en línea recta (`nearestGate`, entre los lugares con slug `puerta-N`) y se planifica desde ella.
  - El resultado lleva `fromGate: placeId`.
  - Si no hay puertas cargadas, o la puerta tampoco tiene camino cerca, se da el error de hoy (RF-46.14).
- **Store:** cuando el resultado trae `fromGate`, el origen pasa a la puerta y el aviso queda: «Estás fuera del campus. La ruta empieza en la {Puerta N}, la más cercana a ti.» (RF-46.12). Como el cambio está en `planRoute`, vale igual desde el mapa (RF-46.13).
- **Destino lejos** o **origen en un lugar lejano:** sin cambios (RF-46.14).

## 5. Decisiones
| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| Campo `route` nuevo con slugs | Reusar `destination` (coordenadas) y añadir `origin` en coordenadas | La web abre el diálogo con lugares, no con puntos; con slugs se ven sus nombres |
| Origen solo con «desde» o «de … a» | Cualquier «de» antes de un lugar | «Cafetería de la Facultad…» tiene «de» dentro del nombre o justo antes |
| Puerta en `planRoute` | Solo en el flujo del chat | «Mi ubicación» igual en toda la app (pregunta abierta 3) |
| La puerta reemplaza el origen en el campo | Dejar «Mi ubicación» con una nota | Lo pide RF-46.12; el usuario ve desde dónde empieza la ruta |
| Mantener `draw_route` y `destination` | Quitarlos | No rompen nada y el cliente viejo en caché sigue funcionando |

## 6. Estrategia de pruebas
| Requisito | Test |
|---|---|
| RF-46.2, 46.3, 46.5 | `test_intent.py` › `split_route` con «desde X hasta Y», «de X a Y», «del X al Y», «cómo llego a X», «cafetería de la facultad», mismo lugar |
| RF-46.1, 46.2, 46.4 | `test_engine.py` › `route` con origen y destino, invitación nueva, destino primero en `locations`; una pregunta *por* un lugar sin `route` |
| RF-46.15 | `test_usage_api.py` › acepta `origin: "chat"` |
| RF-46.6, 46.7 | `PlaceLinkCard.test.tsx` › con `route`, «Cómo llegar» abre el diálogo con el destino y navega a `/mapa`; sin `route`, solo «Ver en el mapa» |
| RF-46.8, 46.9 | `useRouteStore.test.ts` › `openDialog(..., 'chat', { originId })` pone el origen; sin él y con permiso usa «Mi ubicación»; sin permiso lo deja vacío y no llama a `locate` |
| RF-46.10 | `AssistantMessage.test.tsx` › solo la tarjeta del destino de ese mensaje lleva «Cómo llegar» |
| RF-46.11, 46.12, 46.14 | `planRoute.test.ts` › «Mi ubicación» lejos → ruta desde la puerta más cercana con `fromGate`; un lugar lejos o un destino lejos → error de hoy; sin puertas → error de hoy. `RouteResult.test.tsx` › aviso de la puerta |
| RF-46.15 | `useRouteStore.test.ts` › `track` con `origin: 'chat'`; `format.ts` › etiqueta «Chat» |

**A mano:** con Gemini real, los escenarios 1 a 4. El escenario 5 se prueba con la ubicación simulada (`dev/simulateLocation.ts`) puesta fuera del campus.

## 7. Riesgos
- **Frases raras** («de la biblioteca quiero ir al comedor»): la regla cubre las formas habituales. Si se equivoca, el diálogo permite corregir el origen antes de iniciar.
- **Puertas cerradas** o de horario limitado: no se sabe con los datos de hoy. Se elige por distancia; queda anotado.

## 8. Historial
- 2026-11-30 · Plan creado.
- 2026-11-30 · T1 a T8 hechos. Cambio respecto al plan: las rutas del chat se cuentan solo con `route_request` (`app/usage/stats.py` deja de sumar `chat_logs.draw_route`) para no contarlas dos veces. El aviso de la puerta va dentro del resultado de la ruta (`fromGate`), no en `notice`, para que se vea junto a la distancia. La etiqueta del panel ya existía («Asistente»).
