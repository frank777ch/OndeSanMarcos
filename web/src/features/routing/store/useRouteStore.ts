import { create } from 'zustand'
import { useLocationStore } from '../../map/store/useLocationStore'
import { track, type RouteSource } from '@/lib/usage/track'
import { planRoute, type PlannedRoute, type RoutePoint, type RouteResult } from '../utils/planRoute'

export type RouteStatus = 'idle' | 'locating' | 'calculating' | 'done'

interface RouteState {
  open: boolean
  origin: RoutePoint | null
  destination: RoutePoint | null
  status: RouteStatus
  /** Resultado del último cálculo; `null` si falta origen o destino. */
  result: RouteResult | null
  /** Ruta que se está dibujando en el mapa (la última que se inició); independiente de lo que se edite en el diálogo. */
  activeRoute: PlannedRoute | null
  /** Mensaje cuando «Mi ubicación» no se pudo usar. */
  notice: string | null
  /** Punto de la ruta (lng/lat) sobre el que está el cursor o el dedo; ahí se muestra la «X» para quitarla. */
  routeHover: [number, number] | null
  setRouteHover: (point: [number, number] | null) => void
  /** Oculta la «X» pasado un tiempo, salvo que se cancele antes. */
  scheduleHide: (ms?: number) => void
  cancelHide: () => void
  /** Desde dónde se abrió el diálogo (para las estadísticas, HU-41). */
  source: RouteSource
  /**
   * Abre el diálogo; `source` dice desde dónde (planificador, ficha del lugar o chat). Desde el
   * chat el origen se reemplaza: `originId` si la pregunta lo nombró, «Mi ubicación» si ya hay
   * permiso, o vacío (HU-46, RF-46.8/46.9).
   */
  openDialog: (destinationId?: number, source?: RouteSource, options?: { originId?: number | null }) => void
  closeDialog: () => void
  setOrigin: (point: RoutePoint | null) => void
  setDestination: (point: RoutePoint | null) => void
  swap: () => void
  /** Dibuja la ruta calculada y cierra el diálogo. No hace nada si no hay una ruta válida. */
  startRoute: () => void
  clearActiveRoute: () => void
  chooseMyLocation: () => Promise<void>
}

export const NO_LOCATION_NOTICE = 'No podemos usar tu ubicación. Elige un lugar como punto de partida.'
export const LOCATE_FAILED_NOTICE = 'No pudimos obtener tu ubicación.'

/** Descarta resultados de cálculos que el usuario ya dejó atrás (RF-13.25). */
let requestId = 0
let hideTimer: ReturnType<typeof setTimeout> | undefined

export const useRouteStore = create<RouteState>((set, get) => {
  const recompute = () => {
    const id = ++requestId
    const { origin, destination } = get()
    if (!origin || !destination) {
      set({ status: 'idle', result: null })
      return
    }
    set({ status: 'calculating', result: null })
    // Un turno al navegador para que el indicador se pinte antes del cálculo.
    setTimeout(() => {
      if (id !== requestId) return
      const result = planRoute(origin, destination)
      // Fuera del campus la ruta parte de una puerta: el campo de origen la muestra (RF-46.12).
      set(result.ok && result.fromGate ? { status: 'done', result, origin: result.route.origin } : { status: 'done', result })
    }, 0)
  }

  return {
    open: false,
    origin: null,
    destination: null,
    status: 'idle',
    result: null,
    activeRoute: null,
    notice: null,
    routeHover: null,
    source: 'planner',

    setRouteHover: (point) => {
      clearTimeout(hideTimer)
      set({ routeHover: point })
    },
    scheduleHide: (ms = 300) => {
      clearTimeout(hideTimer)
      hideTimer = setTimeout(() => set({ routeHover: null }), ms)
    },
    cancelHide: () => clearTimeout(hideTimer),

    openDialog: (destinationId, source = 'planner', options) => {
      set({ open: true, notice: null, source })
      if (destinationId) get().setDestination({ kind: 'place', placeId: destinationId })
      if (source !== 'chat') return // desde el mapa se conserva el origen elegido (RF-13.6)
      const originId = options?.originId
      if (originId) {
        get().setOrigin({ kind: 'place', placeId: originId })
      } else if (useLocationStore.getState().permission === 'granted') {
        void get().chooseMyLocation()
      } else {
        // Sin permiso no se pide: el diálogo enfoca el origen vacío (RF-46.9, RF-13.4).
        get().setOrigin(null)
      }
    },
    closeDialog: () => set({ open: false }),

    setOrigin: (point) => {
      set({ origin: point, notice: null })
      recompute()
    },
    setDestination: (point) => {
      set({ destination: point })
      recompute()
    },
    swap: () => {
      set((s) => ({ origin: s.destination, destination: s.origin, notice: null }))
      recompute()
    },

    startRoute: () => {
      const { result, origin, destination, source } = get()
      if (!result?.ok) return
      set({ activeRoute: result.route, open: false })
      // Ruta calculada (RF-41.3). Si el destino es «Mi ubicación» no hay lugar que contar.
      if (destination?.kind === 'place') {
        track({
          kind: 'route_request',
          place_id: destination.placeId,
          origin: source,
          origin_kind: origin?.kind === 'my-location' ? 'my_location' : 'place',
        })
      }
    },
    clearActiveRoute: () => {
      clearTimeout(hideTimer)
      set({ activeRoute: null, routeHover: null })
    },

    chooseMyLocation: async () => {
      const { permission } = useLocationStore.getState()
      if (permission === 'denied' || permission === 'unsupported') {
        set({ notice: NO_LOCATION_NOTICE })
        return
      }
      requestId++
      set({ status: 'locating', result: null, notice: null })
      const position = await useLocationStore.getState().locate()
      if (position) {
        get().setOrigin({ kind: 'my-location', coordinates: position.coordinates })
        return
      }
      // Si la lectura falló porque se negó el permiso, el mensaje es el de «sin ubicación».
      const denied = useLocationStore.getState().permission === 'denied'
      get().setOrigin(null)
      set({ notice: denied ? NO_LOCATION_NOTICE : LOCATE_FAILED_NOTICE })
    },
  }
})
