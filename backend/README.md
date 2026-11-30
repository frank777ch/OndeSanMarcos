# ⚙️ Backend — OndeSanMarcos (Asistente RAG)

API del **asistente IA del campus** basada en **RAG (Retrieval-Augmented Generation)**.
Implementa el endpoint `POST /api/chat` que **ya consume el frontend** (la app apunta
por defecto al backend desplegado en Render). En **producción** corre con **LLM real
(Gemini `gemini-2.5-flash`)** sobre el **corpus oficial** del campus y **recuperación
semántica con pgvector** (Postgres + embeddings Gemini `gemini-embedding-001`, 768
dims, similitud coseno HNSW). Si `DATABASE_URL` no está definida, cae con gracia a una
recuperación **local** (bag-of-words). Para desarrollo y pruebas también corre
**aislado en modo mock** (embeddings + LLM deterministas, sin llaves ni servicios
externos).

> Diseño y contexto general: ver [`/documents/03-backend-rag.md`](../documents/03-backend-rag.md).

---

## 🧩 Arquitectura

```
backend/
├── app/
│   ├── main.py            # FastAPI: /health + router del chat
│   ├── config.py          # Settings (pydantic-settings): RAG_USE_MOCK, top_k, umbral, DATABASE_URL...
│   ├── api/chat.py        # POST /api/chat y /api/chat/stream (por partes) → motor RAG
│   ├── schemas/chat.py    # ChatRequest (con history) / ChatTurn / ChatResponse / LocationResult / Coordinate
│   ├── knowledge/         # base de conocimiento
│   │   ├── places.py      #   lugares del campus (37, espejo del front)
│   │   ├── corpus.py      #   corpus oficial (41 docs, derivado de sources/unmsm_info.md)
│   │   ├── entries.py     #   entradas aprobadas (respaldo versionado del conocimiento)
│   │   ├── entries/       #   JSON de entradas (gaps_review.json)
│   │   └── sources/       #   documento oficial verificado (fuente única)
│   └── rag/               # motor RAG
│       ├── guardrails.py       #   filtro de alcance UNMSM: léxico + raíces (HU-2.4)
│       ├── intent.py           #   intención de navegación (HU-2.3)
│       ├── embeddings.py       #   mock bag-of-words + Gemini real (gemini-embedding-001)
│       ├── vector_store.py     #   almacén vectorial en memoria (coseno, usado por el mock)
│       ├── pgvector.py         #   retriever real: Postgres pgvector (match_documents)
│       ├── ingestion.py        #   pipeline de ingesta (carga, troceado, embeddings)
│       ├── retriever.py        #   indexa por fragmentos + recuperación top-k
│       ├── llm.py              #   mock anclado al contexto + Gemini/OpenAI/Anthropic reales
│       ├── providers.py        #   selección de proveedores mock vs reales
│       ├── engine.py           #   orquestación del pipeline
│       ├── ingest_pgvector.py  #   ingesta a Postgres (corpus + entradas → pgvector)
│       ├── find_gaps.py        #   detecta lugares sin descripción y redacta borradores (Gemini)
│       └── upload_entries.py   #   sube entradas aprobadas a Postgres
└── tests/                 # pytest (76): guardrails, retriever, ingesta, pgvector, proveedores, motor, enrutamiento, entradas, endpoint
```

Pipeline de una consulta:

```mermaid
flowchart LR
    q["POST /api/chat<br/>{ query, history? }"] --> f["Seguimiento (HU-42)<br/>pregunta que se entiende sola"]
    f --> g{"Guardrails<br/>¿tema UNMSM?<br/>(léxico + raíces,<br/>o búsqueda ≥ umbral de admisión)"}
    g -->|No| d["Declina"]
    g -->|Sí| r["Retriever<br/>pgvector (Postgres)<br/>+ embeddings Gemini"]
    r --> p["Detección de lugares<br/>(keywords + mejor doc)"]
    p --> l["LLM Gemini<br/>respuesta anclada"]
    l --> m["Lugares que nombra<br/>la respuesta (HU-44)"]
    m --> resp["{ answer, locations,<br/>draw_route, destination }"]
```

> Sin `DATABASE_URL`, el `Retriever` local (bag-of-words) sustituye al paso
> de pgvector; en modo mock todo el pipeline es determinista (sin red).

---

## 🚀 Puesta en marcha

Requiere **Python 3.11+**.

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows  (en Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt

# Configuración (opcional: por defecto ya corre en modo mock)
copy .env.example .env          # Windows  (Linux/Mac: cp .env.example .env)
```

### Ejecutar la API

```bash
uvicorn app.main:app --reload
```

- Healthcheck: http://localhost:8000/health
- Documentación interactiva (Swagger): http://localhost:8000/docs

### Probar el endpoint

```bash
curl -X POST http://localhost:8000/api/chat ^
  -H "Content-Type: application/json" ^
  -d "{\"query\": \"horario de la biblioteca\"}"
```

Respuesta:

```json
{
  "answer": "La Biblioteca Central Pedro Zulen abre de lunes a viernes de 7:30 a 20:00 y los sábados de 8:00 a 17:00. Toca \"Ver en mapa\" para ubicarlo.",
  "locations": [
    { "id": "biblioteca-central", "name": "Biblioteca Central Pedro Zulen", "schedule": "Lun–Sáb 8:00–20:00 · Requiere carné de biblioteca · Tel: 619-7000 anexo 7701" }
  ],
  "draw_route": false,
  "destination": null,
  "route": null
}
```

### Ejecutar las pruebas

```bash
pytest                      # unitarias (sin red, sin base, sin Gemini)
```

Con `DATABASE_URL` definida también corren las pruebas de **integración**
(`tests/integration/`) contra Postgres. Crean su propia base `<nombre>_test`, le
aplican las migraciones y la borran al terminar: **nunca tocan la base de
desarrollo**. Sin `DATABASE_URL` se omiten.

---

## 🗄️ Base de datos (Postgres + pgvector)

La recuperación semántica usa un Postgres con la extensión **pgvector**. En
desarrollo corre en Docker; el esquema lo crea **Flyway** con migraciones SQL
versionadas en `db/migrations/` (`V1__pgvector_schema.sql`: extensión `vector`,
tabla `documents`, índice HNSW y la función `match_documents`). Una migración ya
aplicada no se edita: un cambio va en una migración nueva (`V2__...sql`).

Desde la raíz del repo, con Docker:

```bash
./scripts/dev.sh                 # base de datos + migraciones (Docker) + backend + web (local)
./scripts/dev.sh ingest          # embebe el corpus general y la ficha de cada lugar, y los carga en la base
./scripts/dev.sh reindex-places  # vuelve a sincronizar todos los lugares con el asistente (HU-29)
./scripts/dev.sh psql            # consola SQL
./scripts/dev.sh db-dump         # copia de seguridad de los vectores (backend/db/dumps/)
./scripts/dev.sh db-restore      # restaura el último dump, sin llamar a Gemini
./scripts/dev.sh db-snapshot     # guarda tu base como migraciones (catálogo, vectores y uso del panel) para versionarlas
./scripts/dev.sh db-reset        # BORRA la base y la recrea vacía (pide confirmación)
```

Para usar los vectores hay que poner `RAG_USE_MOCK=false` en `backend/.env` (con
`LLM_PROVIDER=gemini` y `LLM_API_KEY`) y haber ingerido el corpus. Si la tabla está
vacía, `POST /api/chat` responde **503** con «La base de conocimiento está vacía;
ejecuta ./scripts/dev.sh ingest». Si la base no responde, también **503**.

### Cuidar la cuota de Gemini

Cada fragmento necesita una llamada de embeddings, y cada consulta del chat hace
otra, además de la que redacta la respuesta. Por eso:

- La base **no se borra por accidente**: `down` y `clean` la conservan; solo
  `db-reset` la borra, y pide confirmación.
- `ingest` se **niega a sobrescribir** una tabla con datos salvo `--force`.
- Los embeddings se guardan en `backend/.rag_cache/` (ignorada por git): reingerir
  un texto sin cambios **no vuelve a llamar a Gemini**. Al terminar, `ingest`
  indica cuántos se pidieron a Gemini y cuántos vinieron de la caché.
- Ante un error de límite (429/5xx) se reintenta con espera creciente (1, 2, 4,
  8, 16 s). Si se agota, la ingesta falla **sin tocar la tabla**; lo ya embebido
  queda en la caché.
- Las consultas repetidas se resuelven desde una caché en memoria.
- `db-dump` guarda los vectores en un archivo: sirve de respaldo y para
  restaurarlos sin gastar cuota.
- `db-snapshot` guarda tu base como **migraciones repetibles de Flyway**, que sí se versionan en
  git. Así una base nueva queda igual a la tuya al migrar, también si se despliega con imágenes y
  sin `deploy.sh`:
  - `R__catalog_snapshot.sql`: categorías, lugares y eventos, con los mismos ids;
  - `R__documents_snapshot.sql`: los vectores, sin llamar a Gemini;
  - `R__usage_snapshot.sql`: el uso del panel (`usage_events` y `chat_logs`, simulado o no) con sus
    fechas exactas.

  Flyway las aplica en ese orden (alfabético) y las repite cuando cambia el archivo. Cada tabla solo
  se llena si está **vacía**, así que nunca pisa datos existentes (las fichas creadas desde el panel,
  el uso real); después ajusta la secuencia del id. Las portadas están en Garage, no en la base: no
  van en los snapshots. Hay que volver a ejecutarlo (y hacer commit) cuando cambien los datos, tras un
  `ingest --force` o si cambia el modelo de embeddings.

### Los lugares y el asistente (HU-29)

La fuente de los lugares es la tabla `places`; `db/seed/places.json` es solo su punto de partida.
El asistente conoce cada lugar por una **ficha** en `documents` (`source_type = 'place'`,
`source_id` = el slug del lugar), armada con `app/places/document.py`. El corpus general
(`app/knowledge/corpus.py`) solo tiene lo que no es un lugar: sedes, preguntas frecuentes,
transporte.

- Crear, editar o despublicar un lugar desde el panel actualiza su ficha al momento: una llamada
  de embeddings por fragmento, no un reingreso completo (`app/places/sync.py`). Si el servicio de
  embeddings falla, el cambio se guarda y `rag_sync` vale `failed`; `POST …/reindex` lo repite.
- El motor detecta lugares con `app/places/directory.py` (tabla `places`, copia en memoria que
  caduca a los 60 s y se refresca al sincronizar). La palabra clave debe coincidir como **palabra
  completa**, y los lugares despublicados no se nombran ni aportan fragmentos.
- Con `RAG_USE_MOCK=true` o sin `DATABASE_URL` el asistente lee `places.json` y `rag_sync` vale
  `skipped`.

### Variables

| Variable | Para qué |
|---|---|
| `DATABASE_URL` | Cadena de conexión. `./scripts/dev.sh` la fija a `localhost:5432` (la base corre en Docker); `./scripts/preview.sh` usa el host `db` dentro de Docker (ver `.env.example`) |
| `DB_CONNECT_TIMEOUT` | Segundos máximos para conectar antes de responder 503 (por defecto 3) |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Administrador inicial: al arrancar se crea en `admin_users` si no existe (contraseña hasheada con bcrypt, máx. 72 bytes). Si ya existe no se modifica. `DATABASE_URL` es obligatoria: sin ella la app no arranca y lo informa; cambia la contraseña fuera de desarrollo |
| `JWT_SECRET` | Secreto para firmar los tokens del administrador (**obligatoria**, ≥ 32 caracteres; sin ella la app no arranca). Genérala con `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Vida del token en minutos (por defecto 60, sin renovación) |

---

## 📍 Lugares del campus (tablas `places` y `place_categories`)

Los lugares viven en Postgres (migración `V3__places.sql`): nombre, categoría,
coordenadas (`lat`, `lng`), palabras clave y los campos de la ficha (horario,
teléfono, anexo, descripción, carreras, servicios, cómo llegar…). El `id` es un
número autoincremental (migración `V6`) y el nombre estandarizado en minúsculas y con
guiones vive aparte, en `slug` (`fisi`, `biblioteca-central`): único, estable (no cambia al
renombrar el lugar) y generado del nombre en los lugares nuevos. La sigla (`FISI`, `FCA`…) es otro
dato, opcional: `short_name` (migración `V10` y `places.json` la rellenan; el `name` no la repite). `is_published` permite ocultar un lugar sin borrarlo.

```bash
./scripts/dev.sh seed-places    # carga db/seed/places.json; no pisa lo que ya existe
```

- La carga es **idempotente**: una segunda corrida no inserta nada y las ediciones
  hechas después se conservan. Si la semilla tiene un lugar inválido, no escribe
  nada y el error nombra el lugar.
- Tras `db-reset` hay que volver a correr `seed-places` (las migraciones crean las
  tablas vacías). Para rehacer un lugar, bórralo con `psql` y vuelve a cargar.
- **Portadas.** Las fotos de la ficha (`db/seed/place-images/<slug>.jpg`, con autor y licencia en
  `credits.json`) viven en Garage, un almacén S3 en Docker (`docker-compose.yml`, solo desarrollo).
  `./scripts/dev.sh place-images` (y `up`) las sube y rellena `image_url` con
  `http://localhost:3902/<slug>.jpg` solo donde esté vacío, así que no pisa lo editado desde el panel.
  Un lugar sin foto no muestra nada en la ficha.
  Desde el panel, el formulario del lugar sube la imagen con `POST /api/admin/place-images` (JPG, PNG o
  WebP de hasta 5 MB; el tipo se valida por los bytes): la guarda en `uploads/` del mismo bucket y devuelve
  la dirección pública que queda en `image_url`. Necesita `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`,
  `S3_BUCKET`, `S3_REGION` y `PLACE_IMAGES_PUBLIC_URL`; en desarrollo salen de `infra/garage/dev.env` (llave
  fija y pública, solo para el Garage local). Sin ellas el endpoint responde 503. Una imagen que se sube y luego
  no se guarda (o se reemplaza) queda huérfana en el bucket: no se borra sola. Desde el celular por la IP de la red local las fotos
  no cargan (Garage no admite una IP como nombre de bucket) y la ficha las oculta.
- `db/seed/places.json` es la semilla versionada; `db/seed/place_id_map.json` traduce
  los ids antiguos de la web (`"8"`) a los slugs (`fisi`). La semilla identifica cada lugar
  por `slug` (y su padre por `parent_slug`); el `id` lo asigna la base, así que una segunda
  corrida no cambia ni consume ids. La semilla **no** depende de
  `places.ts`, `places.py` ni del corpus.
- La semilla se generó una sola vez a partir de los datos que la web tenía en el código
  (ya retirados, HU-28); desde entonces la fuente de verdad es la base de datos y este JSON
  es solo el punto de partida para un entorno nuevo. Desde HU-29 también absorbió la información
  de los lugares que estaba en el corpus y en `CAMPUS_PLACES`: es la única fuente inicial.

### API pública de lugares (solo lectura, sin autenticación)

| Endpoint | Devuelve |
|---|---|
| `GET /api/place-categories` | Categorías (`id` numérico, `slug`, `label`, `color`), ordenadas por `sort_order`. |
| `GET /api/places` | Lugares **publicados**, ordenados por nombre. Filtro opcional `?category=<id numérico>` (una categoría inexistente da `[]`; un valor que no es número, 422). |
| `GET /api/places/{id}` | Un lugar publicado. `id` numérico. Si no existe, está oculto o no es un número: el mismo `404`. |

Cada lugar trae `id` (número), `slug`, `name`, `short_name`, `category_id` (número), `lat`, `lng`, `keywords`,
`description`, `schedule`, `detailed_schedule`, `phone`, `annex`, `email`, `website`,
`access_hint`, `careers`, `services`, `usage`, `image_url`, `parent_place_id`,
`is_published` y `updated_at`. Las listas
sin datos son `[]` y los textos sin dato, `null`. No se exponen `created_at` ni
`updated_by`. Con la base apagada responden `503`.

**Caché:** las respuestas `200` llevan `Cache-Control: public, max-age=60` y un `ETag`
(hash del contenido). Con `If-None-Match` vigente responden `304` sin cuerpo; un cambio
en la base cambia el `ETag`. Tras editar un lugar, un visitante puede ver el dato
anterior hasta 60 s.

```bash
curl -i http://localhost:8000/api/places/fisi
curl -i http://localhost:8000/api/places/fisi -H 'If-None-Match: "<etag>"'   # 304
curl 'http://localhost:8000/api/places?category=5'
```

#### Búsqueda de lugares (`GET /api/places/search?q=`)

Pública, solo lugares publicados. Busca en `places` con Postgres (`unaccent` + `pg_trgm`, migración V5; **no usa pgvector ni embeddings**): ignora tildes y mayúsculas y tolera errores de escritura (`bibliotca` → Biblioteca). Orden por niveles: sigla o palabra clave exacta, el nombre empieza con el texto, el nombre lo contiene, una palabra clave lo contiene y, por último, coincidencia aproximada (solo con 3+ caracteres). `q` de 2 a 100 caracteres (con menos de 2, lista vacía); `limit` de 1 a 20 (por defecto 8). Misma caché (`ETag`, 60 s) que el resto de la API pública. Sin índices: con decenas de lugares un escaneo es más barato; si el catálogo crece, agregar un índice GIN `gin_trgm_ops` sobre `immutable_unaccent(lower(name))`.

### API de administración de lugares (requiere sesión de administrador)

Todas las rutas llevan `Authorization: Bearer <token>` (se obtiene en `POST /api/auth/login`; en `/docs`, botón «Authorize») y responden con `Cache-Control: no-store`. Sin token válido: 401.

| Método y ruta | Qué hace |
|---|---|
| `GET /api/admin/places` | Todos los lugares, también los ocultos, con `created_at` y `updated_by`. Filtros: `category`, `published`, `q` (sin tildes ni mayúsculas; nombre, sigla, palabras clave e id). |
| `GET /api/admin/places/{id}` | Ficha completa, publicada o no. |
| `POST /api/admin/places` | Crea un lugar (201 + `Location`). El `id` (número incremental) y el `slug` (del nombre, con `-2`, `-3`… si ya existe) los asigna el sistema; no se aceptan en el cuerpo. |
| `PUT /api/admin/places/{id}` | **Reemplazo completo**: lo que no se envía queda vacío. Para despublicar: `is_published: false`. |
| `DELETE /api/admin/places/{id}` | Borra el lugar y su ficha del asistente (200 + `rag_sync`). 409 si contiene otros lugares. |
| `POST /api/admin/places/{id}/reindex` | Repite la sincronización con el asistente. |
| `GET/POST /api/admin/place-categories`, `PUT/DELETE /api/admin/place-categories/{id}` | Categorías con su `places_count`. El `id` y el `slug` (de la etiqueta; `-2`, `-3`… si ya existe) los asigna el sistema. Solo se borra una categoría sin lugares (409 si tiene). |

Un lugar se puede **despublicar** (`is_published: false`) o **borrar**.

Campos obligatorios: `name`, `category_id`, `lat`, `lng` (dentro del área del campus: lat -12.070…-12.043, lng -77.096…-77.069). Un campo desconocido, un `id` o `slug`, una categoría o un lugar contenedor inexistente, un correo mal escrito o una URL que no sea `http(s)` dan **422** con `detail: [{loc: ["body", "<campo>"], msg}]`.

Las respuestas de crear, editar y reindexar traen `rag_sync`: `ok` (la ficha del lugar ya está al día en el asistente), `skipped` (asistente en modo de prueba o sin base de datos) o `failed` (el cambio **sí** se guardó; se repite con `/reindex`). La conexión con el asistente vive en `app/places/sync.py`.

```bash
TOKEN=$(curl -s localhost:8000/api/auth/login -H 'content-type: application/json' \
  -d '{"username":"admin","password":"..."}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s localhost:8000/api/admin/places -H "Authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' \
  -d '{"name":"Laboratorio de Redes","category_id":1,"lat":-12.0535,"lng":-77.0857}'
```

## 📅 Eventos del campus (tabla `events`)

Charlas, ferias, campeonatos… Cada fecha es un evento aparte (no hay recurrencia). Se administran desde el panel (pestaña «Eventos») y el asistente los conoce.

- **Público:** `GET /api/events` (sin autenticación, cacheable 60 s): eventos publicados, no cancelados y que aún no terminaron, por fecha de inicio. Un evento sin `place_id` (virtual) también sale; el mapa solo dibuja los que tienen lugar.
- **Administración** (sesión de administrador): `GET/POST /api/admin/events`, `GET/PUT/DELETE /api/admin/events/{id}`, `POST /api/admin/events/{id}/reindex`. Igual que en lugares, `PUT` reemplaza todos los campos y la respuesta trae `rag_sync` (`ok`, `skipped` o `failed`). Un lugar con eventos no se puede borrar (409).
- **Horas:** se guardan en UTC y se escriben siempre en hora de Lima (UTC-5). Una fecha sin zona se toma como hora de Lima. Sin `ends_at`, el evento termina a la medianoche de Lima del día de inicio.
- **Asistente:** cada evento publicado y vigente es un documento `source_type='event'` con `metadata.expires_at`; `match_documents` (V13) deja de devolverlo al terminar, sin tareas programadas. Despublicar o borrar quita el documento; cancelar lo mantiene diciendo «CANCELADO». El prompt incluye «Hoy es …» para que compare fechas. Para rehacer todos: `./scripts/dev.sh reindex-events`.

## 📊 Registro de uso y estadísticas (HU-41)

Tablas `usage_events` y `chat_logs` (migración V14). Guardan el uso **anónimo** de la web para la pestaña «Estadísticas» del panel.

- **`POST /api/usage`** (público): lotes de 1 a 20 eventos (`visit`, `place_view`, `search`, `route_request`, `event_view`) con un `session_id` aleatorio por pestaña. Solo acepta los tipos y campos conocidos (422 si no) y tiene un límite de 60 peticiones por minuto por cliente (429). Responde 204 y guarda en segundo plano.
- **`POST /api/chat`** registra cada consulta después de responder: texto, resultado (`answered`, `no_info`, `out_of_scope` o `error`), lugares devueltos, si trazó ruta y tiempo de respuesta. Si el registro falla, el chat responde igual.
- **Estadísticas** (sesión de administrador): `GET /api/admin/stats/{summary,activity,rankings,gaps}?from=YYYY-MM-DD&to=YYYY-MM-DD` (días de Lima; por defecto los últimos 30, máximo 365).
- **Privacidad:** no se guarda IP ni user agent (la IP solo se usa en memoria para el límite). Antes de guardar, los correos se reemplazan por `[correo]` y las secuencias de 7 o más dígitos por `[número]`. A los 90 días el texto pasa a `null` y la fila se conserva para los conteos; la purga corre al arrancar y una vez al día.
- **Sin claves foráneas** a `places`/`events`: `deploy.sh restore` trunca esas tablas con `cascade` y se llevaría el registro. `export-data.sh` no exporta estas tablas.
- **Datos simulados:** `./scripts/dev.sh stats-demo [--weeks N]` genera semanas de uso verosímil sobre los lugares y eventos reales (`simulated = true`; al repetirlo se regeneran desde cero). `./scripts/dev.sh stats-demo --clear` los borra sin tocar el uso real. Fuera de `APP_ENV=development` el comando se niega a correr.
- **En una prueba de despliegue** (en el VPS): `./scripts/deploy.sh stats-demo` hace lo mismo, tras pedir confirmación; por dentro pasa `--allow-production`. Córrelo después de un `restore`, porque el restore cambia los ids de los lugares. `./scripts/deploy.sh stats-demo --clear` los borra. No lo uses en una producción con uso real: los datos simulados se mezclarían con él.

## 🔐 Login de administrador

- `POST /api/auth/login` con `{ "username", "password" }` → `{ "access_token", "token_type": "bearer", "expires_in" }`. Credenciales incorrectas: 401 (mismo mensaje exista o no el usuario). Tras 5 intentos fallidos seguidos de un usuario: 429 con `Retry-After` durante 15 minutos (contador en memoria: pensado para una sola instancia).
- `GET /api/auth/me` con `Authorization: Bearer <token>` → `{ "username" }`; 401 si el token falta, está alterado, venció o el administrador ya no existe.
- Para proteger un endpoint nuevo: `admin: str = Depends(get_current_admin)` (`app/auth/dependencies.py`).
- Prueba rápida en `/docs` con el botón «Authorize» tras hacer login.

---

### Perfil y cambio de contraseña (`GET /api/auth/me`, `POST /api/auth/change-password`)

`/me` devuelve `username` y `created_at` (fecha de alta). `POST /api/auth/change-password` (con sesión) recibe `current_password` y `new_password` y responde **204**; la sesión actual sigue valiendo y los demás tokens hasta su vencimiento. Errores: 403 si la actual no es correcta (cuenta en el mismo límite de intentos que el login → 429 con `Retry-After`), 422 si la nueva no cumple la política (8 a 72 bytes, al menos una letra y un número, distinta de la actual). Los 422 de `/api/auth` no repiten el valor recibido para no devolver contraseñas.

## 🔌 Contrato del chat

| Método | Ruta | Body | Respuesta |
|--------|------|------|-----------|
| `POST` | `/api/chat` | `{ "query": string, "history"?: ChatTurn[] }` | `{ "answer", "locations": LocationResult[], "draw_route": bool, "destination": Coordinate?, "route": { "origin": slug?, "destination": slug }? }` |
| `POST` | `/api/chat/stream` | igual que `/api/chat` | NDJSON: `{"type":"delta","text"}`…, `{"type":"done","response": <la de /api/chat>}` o `{"type":"error","message"}` |
| `GET`  | `/health` | — | `{ "status": "ok", ... }` |

`LocationResult = { id, name, schedule? }` · `Coordinate = { latitude, longitude }` ·
`ChatTurn = { role: "user" | "assistant", text }`.

**Preguntas sin palabras del campus (HU-45).** Si la pregunta no pasa los guardrails por palabras
(vocabulario, raíces o lugares), igual se busca en la información oficial. Se admite si el mejor
fragmento publicado llega a `RAG_ADMIT_THRESHOLD`, que nunca baja de `RAG_SCORE_THRESHOLD`. Si no
llega, se responde el mensaje de fuera de tema. La misma búsqueda sirve para responder. Así,
«¿dónde puedo almorzar?» llega al comedor, y «receta de ceviche» se sigue declinando.

Con conversación abierta, la reescritura de HU-42 también puede responder `FUERA_DE_TEMA` (el prompt trae ejemplos): la pregunta se declina sin buscar. Así «receta de ceviche» después de hablar de cafeterías no se completa con una cafetería.

El umbral se calibra con `./scripts/dev.sh calibrate-scope`. El comando busca las preguntas de
`app/rag/scope_examples.json` (del campus y ajenas, ninguna pasa por palabras) con los embeddings
configurados, muestra el mejor puntaje de cada una y sugiere el umbral; sale con 1 si las listas
se solapan. No escribe en la base y gasta una consulta de embeddings por pregunta. **Si cambia el
modelo o la dimensión de los embeddings, hay que recalibrar.**

**Tarjetas de lugar (HU-44).** `locations` lleva, en este orden y sin repetir, hasta 6 lugares:
1. el destino de la ruta, si la hay;
2. los lugares que nombra la pregunta;
3. los que nombra el texto redactado por el LLM, en el orden en que aparecen (`PlaceDirectory.mentions`);
4. el lugar del fragmento más relevante.

Si dos menciones se solapan gana la más larga: «Cafetería de la Facultad de Ingeniería Civil» es solo la cafetería. Una palabra clave que comparten varios lugares («FII») no añade tarjeta, salvo que la pregunta o la búsqueda ya apunten a uno de ellos. Los mensajes fijos y la invitación final no se leen. Si una palabra clave común da tarjetas que sobran, se quita del lugar en el panel de administración.

**Respuesta por partes (HU-43).** `POST /api/chat/stream` recibe el mismo cuerpo, con los mismos
límites, y responde una línea JSON por evento (`application/x-ndjson`): un `delta` por cada trozo
que redacta el LLM y, al final, `done` con la misma respuesta que daría `/api/chat`. El texto final
manda sobre la suma de los trozos.
- Las respuestas sin LLM (fuera de tema, sin información, `RAG_USE_MOCK`) llegan en un solo `delta`.
- Todo lo previo a redactar (seguimiento, guardrails, búsqueda) se hace antes de empezar, así que la base vacía o la IA sin configurar siguen dando 503 en JSON.
- Si el LLM falla a mitad, llega `error` con un mensaje legible y la consulta se registra como `error`.
- Cabeceras `Cache-Control: no-cache` y `X-Accel-Buffering: no`, para que ningún proxy junte el flujo.

La web usa solo este endpoint. `/api/chat` se mantiene igual.

**Preguntas de seguimiento (HU-42).** `history` son los últimos mensajes de la conversación
abierta (como mucho 6, de 1 a 2000 caracteres cada uno; si no, 422). Con ellos el motor
convierte la pregunta en una que se entiende sola antes de los guardrails
(`app/rag/followup.py`): «¿y a qué hora abre?» tras hablar de la Biblioteca Central pasa a
ser una pregunta sobre ella.
- Si no hay `history` o la pregunta nombra un lugar, se usa tal cual.
- Si no, el LLM la reescribe: es una llamada corta más, de 100 tokens.
- Sin LLM (`RAG_USE_MOCK=true`) o si la reescritura falla, se hereda el último lugar de la conversación. Solo se hace con preguntas que parecen de seguimiento: empiezan por «y» o tienen 4 palabras o menos.

La conversación no se guarda. El registro de uso guarda la pregunta entendida, si cambió, en
`chat_logs.understood_query` (V15), enmascarada y con la misma purga a 90 días.
Para consultas de navegación ("cómo llego a…"), `draw_route` es `true`,
`destination` trae las coordenadas del destino (HU-2.3) y `route` trae origen y destino como slugs
(HU-46). El destino es el lugar que va tras «a/al/hasta/hacia/para»; el origen, el que va tras
«desde/de/del», solo si la pregunta tiene «desde» o también un destino marcado
(`app/rag/intent.split_route`). Sin esas palabras, el destino es el primer lugar de la pregunta.
La invitación final dice «Toca "Cómo llegar" para ver la ruta …»: la web abre el planificador con
ellos. Las rutas que se inician así llegan a las estadísticas como `route_request` con origen `chat`;
ya no se cuentan desde `chat_logs.draw_route`, que solo dice que se pidió. El **frontend ya consume este
endpoint por defecto** (apunta al backend de Render; el mock del chat solo se activa
con `EXPO_PUBLIC_USE_MOCK_CHAT=true`).

---

## 🔁 Modo mock vs. proveedores reales

Controlado por `RAG_USE_MOCK` (ver `.env.example`):

| | Modo mock (`true`, tests/local) | Modo real (`false`, **producción**) |
|---|---|---|
| Embeddings | `BagOfWordsEmbedding` (sin deps) | **Gemini** `gemini-embedding-001` (768 dims) *(activo)* |
| LLM | `TemplateLLM` (anclado al contexto) | **Gemini** `gemini-2.5-flash` (u OpenAI/Anthropic) *(activo)* |
| Recuperación | en memoria (bag-of-words) | **Postgres + `pgvector`** (coseno HNSW) · local si falta `DATABASE_URL` |
| Requisitos | `requirements.txt` | + `requirements-llm.txt` (Gemini) + `requirements-pgvector.txt` (Postgres); `LLM_API_KEY` y `DATABASE_URL` |

La selección de implementaciones vive en `app/rag/providers.py` (la usa
`engine.build_engine`). Si en modo real falta una llave o dependencia, se lanza
`RagProviderError` y el endpoint responde **503** con instrucciones. Guía
completa de activación en
[`/documents/07-avance-backend.md`](../documents/07-avance-backend.md).
