/**
 * Registro anónimo de uso de la web (HU-41).
 *
 * `track()` encola el evento y la cola se envía en lotes: cada 5 s, al juntar 20 eventos o al
 * ocultar o cerrar la página. Cualquier error se descarta: la web funciona igual sin registro
 * (RF-41.9). La visita se identifica con un id aleatorio que vive solo en la pestaña (RF-41.5).
 */
import { Config } from '@/config'
import { sendUsage, type UsageBatch } from '@/services/api/usageApi'

export type PlaceViewSource = 'map' | 'search' | 'chat' | 'other'
/** Desde dónde se abrió el planificador; `chat`: «Cómo llegar» del asistente (HU-46). */
export type RouteSource = 'planner' | 'place_card' | 'chat'

export type UsageEvent =
  | { kind: 'visit' }
  | { kind: 'place_view'; place_id: number; origin: PlaceViewSource }
  | { kind: 'search'; query: string; result_count: number; place_id?: number }
  | { kind: 'route_request'; place_id: number; origin: RouteSource; origin_kind: 'my_location' | 'place' }
  | { kind: 'event_view'; event_id: number }

export const FLUSH_INTERVAL_MS = 5_000
export const MAX_BATCH = 20
const SESSION_KEY = 'ondesanmarcos.usage-session'

interface TrackerOptions {
  send: (batch: UsageBatch) => Promise<void>
  enabled: boolean
  sessionId: () => string | null
  intervalMs?: number
}

export interface Tracker {
  track: (event: UsageEvent) => void
  /** Envía todo lo pendiente ya (p. ej. al cerrar la página). */
  flush: () => void
}

export function createTracker({ send, enabled, sessionId, intervalMs = FLUSH_INTERVAL_MS }: TrackerOptions): Tracker {
  let queue: UsageEvent[] = []
  let timer: ReturnType<typeof setTimeout> | undefined

  const flush = () => {
    clearTimeout(timer)
    timer = undefined
    while (queue.length > 0) {
      const events = queue.slice(0, MAX_BATCH)
      queue = queue.slice(MAX_BATCH)
      try {
        void send({ session_id: sessionId(), events }).catch(() => {})
      } catch {
        // Nada: el registro nunca afecta a la web.
      }
    }
  }

  return {
    track: (event) => {
      if (!enabled) return
      queue.push(event)
      if (queue.length >= MAX_BATCH) flush()
      else timer ??= setTimeout(flush, intervalMs)
    },
    flush,
  }
}

function randomUuid(): string | null {
  try {
    if (typeof crypto.randomUUID === 'function') return crypto.randomUUID()
    // Fuera de HTTPS `randomUUID` no existe: se arma un UUID v4 con `getRandomValues`.
    const b = crypto.getRandomValues(new Uint8Array(16))
    b[6] = (b[6] & 0x0f) | 0x40
    b[8] = (b[8] & 0x3f) | 0x80
    const hex = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('')
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
  } catch {
    return null
  }
}

let memorySession: string | null | undefined

/** Id de la pestaña: se guarda en `sessionStorage`, que se borra al cerrarla. Nunca en cookies. */
export function tabSessionId(storage: Pick<Storage, 'getItem' | 'setItem'> | undefined = globalThis.sessionStorage): string | null {
  try {
    const saved = storage?.getItem(SESSION_KEY)
    if (saved) return saved
    const id = randomUuid()
    if (id) storage?.setItem(SESSION_KEY, id)
    return id
  } catch {
    // Sin acceso a `sessionStorage` (modo privado estricto): un id en memoria mientras dure la página.
    if (memorySession === undefined) memorySession = randomUuid()
    return memorySession
  }
}

const tracker = createTracker({
  send: sendUsage,
  // Ni en las pruebas ni con el chat simulado (sin backend).
  enabled: import.meta.env.MODE !== 'test' && !Config.api.useMockChat,
  sessionId: () => tabSessionId(),
})

export const track = tracker.track

/** Registra la visita y envía lo pendiente al ocultar o cerrar la página. Se llama una vez al iniciar. */
export function startUsageTracking(path: string = location.pathname): void {
  if (path.startsWith('/admin')) return
  track({ kind: 'visit' })
  addEventListener('pagehide', tracker.flush)
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') tracker.flush()
  })
}
