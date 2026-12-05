# 1. Arquitectura general

Este documento describe la arquitectura de **OndeSanMarcos** de extremo a extremo: qué piezas existen, **cómo se conecta el frontend con el backend**, qué servicios viven en cada lado y cómo se despliega todo.

> **Vigencia.** Las secciones 1.1–1.7 describen la arquitectura de los sprints 1–3
> (app móvil + backend en Render + Supabase). La arquitectura **actual** —app web,
> panel de administración y todo el sistema en un VPS— está en
> [1.8 Vista global actual](#18-vista-global-actual-web--vps).

---

## 1.1 Visión de alto nivel (diagrama de contexto)

El sistema tiene un **cliente móvil** (React Native) que se comunica con tres proveedores externos: **Supabase** (autenticación + base de conocimiento), el **Backend propio** (asistente IA) y **Mapbox** (mapas). El backend, a su vez, consume un **proveedor LLM** para generar las respuestas del asistente.

```mermaid
graph TD
    user(["Usuario UNMSM<br/>ingresante · estudiante · visitante"])

    subgraph client["Cliente móvil — OndeSanMarcos"]
        app["App React Native + Expo<br/>(Android / iOS)"]
    end

    subgraph cloud["Servicios en la nube"]
        supabase["Supabase<br/>Auth + Postgres + pgvector"]
        backend["Backend API<br/>FastAPI (asistente IA)"]
        mapbox["Mapbox<br/>teselas + estilos 3D"]
        llm["Proveedor LLM<br/>generación de lenguaje"]
    end

    user -->|usa| app
    app -->|"login / sesión (SDK)"| supabase
    app -->|"consultas del chat (HTTPS/JSON)"| backend
    app -->|"render de mapa 3D (SDK)"| mapbox
    backend -->|"recupera contexto (pgvector)"| supabase
    backend -->|"prompt + contexto"| llm

    classDef ext fill:#eef2ff,stroke:#3b5bdb,color:#1e293b;
    classDef cli fill:#e6fffa,stroke:#0d9488,color:#1e293b;
    class supabase,backend,mapbox,llm ext;
    class app cli;
```

---

## 1.2 Arquitectura por capas (frontend ↔ backend)

Vista de "contenedores": los módulos internos de cada lado y el **contrato** que los une (`POST /api/chat`).

```mermaid
graph LR
    subgraph FE["FRONTEND — React Native"]
        direction TB
        ui["UI / Pantallas<br/>auth · map · chat · profile"]
        state["Estado global (Zustand)<br/>useAuthStore · useChatStore · useMapStore"]
        svc["Capa de servicios<br/>apiClient · chatApi · supabase"]
        ui --> state
        ui --> svc
        state --> svc
    end

    subgraph BE["BACKEND — FastAPI"]
        direction TB
        api["Routers / Endpoints<br/>/api/chat · /health"]
        guard["Guardrails<br/>(léxico + raíces + system prompt)"]
        rag["Motor RAG propio<br/>retriever + generación"]
        emb["Embeddings Gemini<br/>+ LLM Gemini"]
        api --> guard --> rag --> emb
    end

    subgraph DATA["DATOS"]
        direction TB
        auth["Supabase Auth"]
        vector["Supabase Postgres<br/>+ pgvector (documents)"]
    end

    svc -->|"SDK supabase-js"| auth
    svc -->|"POST /api/chat { query }"| api
    rag -->|"match_documents (coseno)"| vector
    mapbox["Mapbox SDK"]
    ui -->|render| mapbox

    classDef be fill:#fff7ed,stroke:#ea580c,color:#1e293b;
    classDef data fill:#eef2ff,stroke:#3b5bdb,color:#1e293b;
    class api,rag,guard,emb be;
    class auth,vector data;
```

### Servicios en cada lado

| Lado         | Servicio / Módulo                        | Responsabilidad                                                                              | Estado                       |
| ------------ | ---------------------------------------- | -------------------------------------------------------------------------------------------- | ---------------------------- |
| **Frontend** | `services/supabase/auth.service`         | signUp, signIn, signOut, sesión, listener de auth.                                           | ✅                           |
| **Frontend** | `services/supabase/client`               | Cliente Supabase con persistencia en AsyncStorage.                                           | ✅                           |
| **Frontend** | `services/api/client` (`apiClient`)      | Wrapper `fetch` genérico (GET/POST, JSON, errores).                                          | ✅                           |
| **Frontend** | `services/api/chatApi` (`sendChatQuery`) | Llama `POST /api/chat` con `{ query }`.                                                      | ✅ (consume el backend real) |
| **Backend**  | Router `/api/chat`                       | Recibe la consulta, orquesta RAG, responde `{ answer, locations, draw_route, destination }`. | ✅                           |
| **Backend**  | Guardrails                               | Limita el alcance a temas UNMSM (HU-2.4).                                                    | ✅                           |
| **Backend**  | Motor RAG propio                         | Recupera fragmentos relevantes (pgvector) y genera la respuesta (Gemini).                    | ✅                           |
| **Datos**    | Supabase Auth                            | Usuarios, verificación por correo, sesiones JWT.                                             | ✅                           |
| **Datos**    | Supabase Postgres + `pgvector`           | Documentos institucionales + embeddings Gemini (tabla `documents`).                          | ✅                           |

---

## 1.3 El contrato Frontend ↔ Backend

La frontera entre app y backend es **un único endpoint HTTP**. El cliente ya lo consume (`chatApi.ts`) apuntando por defecto al backend desplegado en Render; el modo mock del chat solo se activa manualmente (`EXPO_PUBLIC_USE_MOCK_CHAT=true`).

**Petición**

```http
POST {EXPO_PUBLIC_API_URL}/api/chat
Content-Type: application/json

{ "query": "¿Cómo llego al Rectorado?" }
```

**Respuesta esperada** (tipada en el front como `ChatResponse`)

```jsonc
{
  "answer": "El Rectorado está en la zona central del campus...",
  "locations": [
    {
      "id": "rectorado",
      "name": "Rectorado",
      "schedule": "Lun–Vie 8:00–17:00",
    },
  ],
}
```

---

## 1.4 Diagrama de despliegue

Dónde corre cada componente en producción.

```mermaid
graph TB
    subgraph device["Dispositivo del usuario"]
        binary["App OndeSanMarcos<br/>(build EAS: APK/IPA)"]
    end

    subgraph eas["Expo / EAS"]
        build["EAS Build<br/>(compilación nativa en la nube)"]
    end

    subgraph host["Hosting del backend"]
        fastapi["FastAPI + Uvicorn<br/>(contenedor)"]
    end

    subgraph saas["SaaS gestionado"]
        sb["Supabase<br/>Auth + DB + pgvector"]
        mb["Mapbox<br/>tiles API"]
        llmapi["LLM API"]
    end

    build -.->|genera| binary
    binary -->|HTTPS| fastapi
    binary -->|HTTPS SDK| sb
    binary -->|HTTPS SDK| mb
    fastapi -->|SQL / REST| sb
    fastapi -->|HTTPS| llmapi

    classDef saas fill:#eef2ff,stroke:#3b5bdb,color:#1e293b;
    class sb,mb,llmapi saas;
```

**Notas de despliegue**

- La app se compila con **EAS Build** (`eas.json`, `projectId` en `app.config.ts`) porque `@rnmapbox/maps` incluye código nativo y **no funciona en Expo Go**.
- La configuración sensible viaja por **variables de entorno** `EXPO_PUBLIC_*` (ver [02-frontend §2.6](./02-frontend.md#26-configuración-y-variables-de-entorno)).
- El backend es un servicio HTTP independiente; puede desplegarse en cualquier host de contenedores.

---

## 1.5 Ciclo de vida de una consulta (extremo a extremo)

Cómo viaja una pregunta del usuario por toda la pila en la arquitectura objetivo (con backend real):

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuario
    participant C as App (ChatScreen)
    participant H as useChat (hook)
    participant A as chatApi / apiClient
    participant B as Backend FastAPI
    participant V as Supabase pgvector
    participant L as LLM

    U->>C: Escribe "¿Cómo llego al Rectorado?"
    C->>H: sendMessage()
    H->>A: sendChatQuery(query)
    A->>B: POST /api/chat { query }
    B->>B: Guardrails (¿es tema UNMSM?)
    B->>V: similarity search (embedding de la query)
    V-->>B: fragmentos relevantes (top-k)
    B->>L: prompt = system + contexto + query
    L-->>B: respuesta en lenguaje natural
    B-->>A: { answer, locations }
    A-->>H: ChatResponse
    H->>C: addMessage(assistant)
    C-->>U: Burbuja + tarjetas "Ver en mapa"
```

> En **modo mock** los pasos 4–11 se reemplazan por `mockChatQuery()`, que empareja la consulta contra `CAMPUS_PLACES` localmente. Ver [05-flujos §5.3](./05-flujos.md#53-conversación-con-el-asistente).

---

## 1.6 Decisiones de arquitectura (resumen)

| Decisión                                  | Motivo                                                                     |
| ----------------------------------------- | -------------------------------------------------------------------------- |
| **Arquitectura por features** en el front | Escala por dominio (auth/map/chat) y aísla responsabilidades.              |
| **Zustand** en vez de Redux               | Mínimo boilerplate; selectores simples; persistencia con middleware.       |
| **Supabase como BaaS**                    | Auth + Postgres + `pgvector` en un solo servicio con tier gratuito.        |
| **RAG con motor propio + pgvector**       | Respuestas ancladas a documentos oficiales → evita alucinaciones (HU-2.2). |
| **Backend separado para el LLM**          | Oculta llaves del LLM y centraliza guardrails fuera del cliente.           |
| **Modo mock conmutable**                  | Permite avanzar la UI del chat sin depender del backend.                   |

---

## 1.7 Vista completa: implementado vs. planificado

Una sola vista de todo el sistema (app móvil + backend + servicios externos) con
el **estado real de cada componente**. Verde sólido = implementado; gris punteado
= planificado / no implementado todavía.

```mermaid
graph TB
    user(["Usuario UNMSM"])

    subgraph app["App móvil — React Native + Expo"]
        direction TB
        onb["Onboarding + Auth (Supabase)"]:::done
        tabs["MainTabs: Mapa · Asistente · Perfil"]:::done
        map3d["Mapa 3D Mapbox<br/>POIs · cámara · avatar"]:::done
        chatui["UI Chat (consume backend real)"]:::done
        stores["Estado Zustand (auth/chat/map)"]:::done
        c2m["Chat→Mapa: consumir draw_route"]:::planned
        route["Motor de rutas (polyline A→B)"]:::planned
        sensors["Avatar + brújula (magnetómetro)"]:::planned
    end

    subgraph be["Backend FastAPI — desplegado en Render (LLM real)"]
        direction TB
        api["POST /api/chat · /health"]:::done
        guard["Guardrails (léxico + raíces)"]:::done
        engine["Motor RAG propio"]:::done
        ingest["Ingesta a pgvector (corpus + entradas)"]:::done
        pgr["Retriever pgvector<br/>(embeddings Gemini)"]:::done
        realllm["LLM real Gemini"]:::done
        prov["Selección de proveedores"]:::done
        tooling["Tooling: find_gaps · upload_entries"]:::done
    end

    subgraph cloud["Servicios externos"]
        sbauth["Supabase Auth"]:::done
        mapbox["Mapbox SDK"]:::done
        sbvec["Supabase pgvector (documents)"]:::done
        llmapi["Gemini (Google AI Studio)"]:::done
    end

    subgraph leg["Leyenda"]
        L1["Implementado"]:::done
        L2["Planificado / no implementado"]:::planned
    end

    user --> app
    onb --> sbauth
    map3d --> mapbox
    chatui --> stores
    chatui -->|"POST /api/chat"| api
    api --> guard --> engine
    engine --> prov
    prov --> pgr --> sbvec
    prov --> realllm --> llmapi
    ingest --> sbvec
    tooling --> sbvec
    c2m -.-> map3d
    route -.-> map3d

    classDef done fill:#dcfce7,stroke:#16a34a,color:#14532d;
    classDef planned fill:#f1f5f9,stroke:#94a3b8,stroke-dasharray:5 5,color:#64748b;
```

---

## 1.8 Vista global actual (web + VPS)

Estado del sistema desde la rama `feat/web` (noviembre 2026). Cambios
principales respecto a 1.1–1.7:

- Nuevo cliente **web** (React + Vite) con mapa 3D propio (three.js sobre
  Mapbox GL), asistente, rutas «Cómo llegar» y avatar que sigue la ubicación.
- **Panel de administración** (`/admin`) con login propio (JWT emitido por el
  backend): lugares, categorías, eventos, portadas y estadísticas de uso.
- La base de conocimiento pasa de Supabase a **Postgres propio con pgvector**,
  versionado con migraciones **Flyway** (ver [09](./09-pgvector-supabase.md)).
- Portadas de lugares en **Garage** (almacenamiento compatible con S3).
- Todo corre en **un VPS de Hetzner** con Docker Compose y **Traefik**
  (ver [10](./10-despliegue-hetzner-traefik.md)); Render queda retirado.

```mermaid
graph TB
    visitante(["Visitante / estudiante UNMSM"])
    admin(["Administrador"])

    subgraph clientes["Clientes"]
        direction LR
        webapp["App web · React + Vite<br/>Mapa 3D (three.js + Mapbox GL)<br/>Asistente · Cómo llegar · Avatar · Eventos"]:::done
        adminui["Panel admin /admin<br/>Lugares · Categorías · Eventos<br/>Portadas · Estadísticas · Perfil"]:::done
        mobile["App móvil · React Native + Expo<br/>build EAS (Android / iOS)"]:::legacy
    end

    cf["Cloudflare<br/>DNS + proxy"]

    subgraph vps["VPS Hetzner · Docker Compose"]
        direction TB
        traefik["Traefik<br/>TLS Let's Encrypt · 80→443 · rate limiting"]
        nginx["web · nginx<br/>build estático de Vite<br/>ondesanmarcos.site"]:::done

        subgraph be["backend · FastAPI + Uvicorn · api.ondesanmarcos.site"]
            direction TB
            pub["API pública<br/>/api/chat · /api/places · /api/events<br/>/api/usage · /health"]:::done
            adm["API admin (JWT)<br/>/api/auth · /api/admin/places · categories<br/>events · place-images · stats"]:::done
            rag["Motor RAG<br/>guardrails · intención · seguimiento<br/>retriever pgvector · generación"]:::done
            sync["Sincronización<br/>lugares y eventos → conocimiento"]:::done
        end

        db[("Postgres 16 + pgvector<br/>documents · places · categories<br/>events · admin_users · usage")]
        migrate["migrate · Flyway<br/>corre en cada despliegue"]
        garage[("Garage · S3<br/>portadas de lugares<br/>img.ondesanmarcos.site")]
    end

    subgraph ext["Servicios externos"]
        gemini["Google Gemini<br/>LLM + embeddings"]
        mapbox["Mapbox<br/>teselas y estilos"]
        supa["Supabase Auth<br/>solo app móvil"]
        render["Render<br/>ondesanmarcos-backend (suspendido)"]:::legacy
    end

    visitante --> webapp
    visitante --> mobile
    admin --> adminui

    webapp -->|HTTPS| cf
    adminui -->|HTTPS| cf
    cf --> traefik
    traefik --> nginx
    traefik --> pub
    traefik --> adm
    traefik --> garage

    pub --> rag
    rag -->|"match_documents (coseno)"| db
    rag -->|"prompt + contexto"| gemini
    pub --> db
    adm --> db
    adm -->|"sube portadas"| garage
    adm --> sync --> db
    migrate --> db

    webapp -->|SDK| mapbox
    mobile -->|SDK| mapbox
    mobile -->|"login / sesión"| supa
    mobile -.->|"API por defecto aún apunta aquí"| render

    classDef done fill:#dcfce7,stroke:#16a34a,color:#14532d;
    classDef legacy fill:#f1f5f9,stroke:#94a3b8,stroke-dasharray:5 5,color:#64748b;
```

**Pendientes que muestra el diagrama**

- La app móvil usa por defecto `https://ondesanmarcos-backend.onrender.com`
  (`frontend/src/constants/config.ts`), servicio hoy suspendido: debe apuntar a
  `https://api.ondesanmarcos.site` o definir `EXPO_PUBLIC_API_URL` en el build.
- La app móvil sigue autenticando con Supabase, mientras el backend ya no lo
  usa; falta decidir si se mantiene o se migra.
- La rama `deploy/vps-produccion` (PR #17, Docker + Caddy) es un esquema de
  despliegue alternativo al de Traefik y no está integrado.
