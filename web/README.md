# OndeSanMarcos Web

Web responsive (Vite + React + TypeScript) para orientarse en el campus de la UNMSM. Sin login ni registro.

## Requisitos
- Node 20+
- Backend FastAPI corriendo (ver `../backend/README.md`) o `VITE_USE_MOCK_CHAT=true`

## Todo con el script (recomendado)
Desde la raíz del repo:
```bash
./scripts/dev.sh          # base de datos (Docker) + backend :8000 + web :5173 en local (Ctrl+C detiene)
./scripts/dev.sh up -d    # en segundo plano
./scripts/dev.sh logs web # logs de un servicio
./scripts/dev.sh test     # tests de backend y web
./scripts/dev.sh down     # detener (clean = también borra backend/.venv y web/node_modules)
```
`./scripts/preview.sh` levanta todo en contenedores, si lo prefieres.
Crea `backend/.env` y `web/.env` desde sus `.env.example` si faltan. El backend arranca en modo mock (sin llaves). Completa `VITE_MAPBOX_TOKEN` en `web/.env` para ver el mapa.

## Solo la web
```bash
cp .env.example .env   # y completa VITE_MAPBOX_TOKEN
npm install
npm run dev            # http://localhost:5173
```

## Scripts
| Comando | Qué hace |
|---|---|
| `npm run dev` | servidor de desarrollo |
| `npm run build` | revisa tipos y genera `dist/` |
| `npm run test` | corre los tests (Vitest) |
| `npm run lint` | oxlint |

El alias `@/` apunta a `src/`.

## Administración de lugares

El área `/admin` (solo con sesión de administrador; se entra por la dirección `/admin/login`) tiene estas pestañas:

- **Perfil**: por ahora vacía.
- **Lugares** (`/admin/lugares`): tabla con todos los lugares, también los ocultos, con búsqueda (sin tildes ni mayúsculas) y filtros por categoría y estado; 20 por página. Cada fila permite **editar**, **despublicar/publicar** (despublicar pide confirmación) y **borrar** (pide confirmación; no se puede si el lugar contiene otros lugares). «Nuevo lugar» y «Editar» abren un diálogo sobre toda la pantalla, con el fondo difuminado, título, X y Esc, con todos los campos de la ficha. La ubicación se elige en un **mapa 2D** de Mapbox (clic o arrastrar el marcador; también se pueden escribir latitud y longitud) y solo se aceptan puntos dentro del área del campus. La categoría y el lugar contenedor son selectores con búsqueda que solo admiten valores existentes. Los errores de validación del servidor salen junto a cada campo.
- **Categorías** (`/admin/categorias`): crear, editar y borrar (solo las vacías). Cada categoría guarda su nombre, color e **ícono** (se elige de una lista; el de los botones del mapa sale de ahí).

Todo se guarda con la API de administración del backend (`/api/admin/...`, ver `backend/README.md`) a través de `src/services/api/adminClient.ts`, el único punto que envía el token. Tras guardar, el mapa público de la misma sesión se actualiza sin recargar. Si el asistente no pudo actualizarse (`rag_sync: failed`), aparece un aviso con «Reintentar».

El mapa del formulario se descarga solo al abrir el diálogo (un chunk aparte). Sin `VITE_MAPBOX_TOKEN` el formulario sigue funcionando escribiendo las coordenadas.

## Estadísticas de uso (HU-41)

La pestaña **Estadísticas** (`/admin/estadisticas`) muestra, para los últimos 7, 30 o 90 días:
- KPIs con su variación frente al periodo anterior.
- Visitas, consultas y rutas por día, con vista de tabla.
- Un mapa de calor por día de la semana y hora de Lima.
- Rankings de lugares vistos, destinos de ruta, lugares que menciona el asistente (y los que nunca menciona) y eventos vistos. Clic en un lugar abre su edición.
- Las preguntas sin respuesta y las búsquedas sin resultado más frecuentes. Una pregunta de seguimiento muestra debajo cómo la entendió el asistente (HU-42).

Los gráficos son SVG propios (sin librería), con los colores `--color-series-*` del tema.

La web pública registra el uso con `track()` (`src/lib/usage/track.ts`). Junta los eventos y los envía en lotes a `POST /api/usage` cada 5 s, al llegar a 20 o al ocultar la página. Registra:
- la visita;
- las fichas de lugar abiertas y su origen;
- las búsquedas, tras 1 s sin escribir o al elegir un resultado;
- las rutas calculadas, con su origen: planificador, ficha o chat (HU-46);
- los eventos que muestra una ficha.

Los errores se descartan sin afectar a la web. No registra nada en las pruebas ni con `VITE_USE_MOCK_CHAT=true`. Para ver el panel con datos en local: `./scripts/dev.sh stats-demo`.

## «Cómo llegar» desde el asistente (HU-46)

Si la pregunta pide ir a un lugar, la respuesta trae `route` y la tarjeta del destino suma «Cómo llegar» (`PlaceLinkCard`). Al tocarlo se va al mapa con el diálogo de ruta abierto (`useRouteStore.openDialog(destino, 'chat', { originId })`):
- con el origen que nombró la pregunta («desde la biblioteca…»);
- si no, con «Mi ubicación» cuando el permiso ya está concedido;
- si no, con el origen vacío y enfocado, sin pedir el permiso.

En todo el planificador, si «Mi ubicación» queda a más de 150 m de los caminos, la ruta parte de la puerta más cercana en línea recta (`nearestGate`: categoría «puertas» o slug `puerta-N`), y el diálogo lo explica.

## Preguntas sugeridas (HU-06)

Con el chat vacío, encima de la caja de texto aparecen 3 preguntas de ejemplo en 3 columnas (también en móvil). Al tocar una se envía, y desaparecen cuando empieza la conversación. Salen al azar de la lista fija `src/features/chat/suggestions.ts` (9 preguntas de hasta 30 caracteres); si se despublica un lugar que nombran, hay que revisarla.

## Conversación con el asistente (HU-42 y HU-43)

La respuesta llega por partes (`POST /api/chat/stream`, una línea JSON por evento; `apiClient.postStream` la lee). «Escribiendo…» se ve hasta el primer trozo. Desde ahí el mensaje crece, y la lista lo sigue si estás al final. Gemini manda trozos grandes, así que el store los muestra a ritmo constante (`reveal` en `useChatStore`: unos 70 caracteres/s, nunca más de 1,5 s por detrás; al instante con «reducir movimiento»). Las tarjetas de lugar aparecen al terminar. Mientras se escribe, el log lleva `aria-busy`, así que los lectores de pantalla anuncian la respuesta completa una sola vez. Si se corta a mitad, el texto queda marcado como incompleto con «Reintentar», que lo reemplaza. Los 30 s de espera cuentan desde el último trozo recibido. El mock también escribe palabra a palabra.

Con cada pregunta, `useChatStore` envía los últimos 6 mensajes de la conversación abierta (`history` en `POST /api/chat`). Así el asistente entiende preguntas de seguimiento como «¿y a qué hora abre?». La primera pregunta va sin `history`. «Reintentar» reenvía el mismo historial, y los errores no forman parte de él. La conversación vive solo en memoria: al recargar la página empieza de cero. El mock (`VITE_USE_MOCK_CHAT=true`) ignora el historial.

## Perfil del administrador

La pestaña **Perfil** (`/admin/perfil`, última del menú; al entrar a `/admin` se abre Lugares) muestra el usuario, la fecha de alta y cuándo vence la sesión. «Cambiar contraseña» abre un diálogo (actual, nueva y confirmación; la nueva: 8 o más caracteres con letras y números). Si la actual es incorrecta el error sale junto a ese campo; tras 5 errores seguidos hay que esperar unos minutos. La sesión sigue abierta tras el cambio.

## Datos del mapa
El mapa de `/mapa` se dibuja con datos de **OpenStreetMap** (© colaboradores de OpenStreetMap, licencia [ODbL](https://opendatacommons.org/licenses/odbl/1-0/); ver https://www.openstreetmap.org/copyright): contorno de la Ciudad Universitaria (relación 6252388), edificios, áreas verdes y las avenidas y calles cercanas. Se descargaron una sola vez con `scripts/fetch-campus-osm.mjs` y se guardan en `src/features/map/data/campus-osm.json` (trae la fecha de descarga); la web no consulta ningún servicio externo para dibujarlo. La atribución debe seguir visible en el mapa, como enlace a la página de derechos de OpenStreetMap. Para actualizar los datos: `node scripts/fetch-campus-osm.mjs`, revisar el resultado y hacer commit.

## Estilos
Tailwind CSS v4. Los tokens (colores, fuentes, radios, sombras) están en `@theme` dentro de `src/index.css`; el tema oscuro los redefine con `data-theme="dark"`.
