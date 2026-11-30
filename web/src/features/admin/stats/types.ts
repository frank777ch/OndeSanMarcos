/** Tipos del panel de estadísticas (HU-41). */

export type RangeDays = 7 | 30 | 90
export const RANGE_OPTIONS: RangeDays[] = [7, 30, 90]

export interface Kpi {
  value: number
  previous: number
}

export interface StatsSummary {
  visits: Kpi
  queries: Kpi
  /** % de consultas sin respuesta (0–100). */
  unansweredPct: Kpi
  unanswered: { noInfo: number; outOfScope: number; error: number }
  routes: Kpi
  placeViews: Kpi
  /** % de búsquedas sin resultado (0–100). */
  emptySearchPct: Kpi
}

export interface DailyPoint {
  /** `YYYY-MM-DD` (día de Lima). */
  date: string
  visits: number
  queries: number
  routes: number
}

export interface StatsActivity {
  daily: DailyPoint[]
  /** 7 × 24: lunes a domingo × hora de Lima. */
  heatmapVisits: number[][]
  heatmapQueries: number[][]
}

export interface PlaceCount {
  placeId: number
  name: string
  count: number
  byOrigin: Record<string, number>
  byOriginKind: Record<string, number>
}

export interface StatsRankings {
  placesViewed: PlaceCount[]
  routeDestinations: PlaceCount[]
  assistantPlaces: PlaceCount[]
  neverMentioned: { placeId: number; name: string }[]
  eventsViewed: { eventId: number; title: string; count: number }[]
}

export interface Gap {
  query: string
  count: number
  /** Solo en las preguntas: `no_info`, `out_of_scope` o `error`. */
  outcome?: string
  /** Solo en las preguntas de seguimiento: cómo la entendió el asistente con la conversación (HU-42). */
  understood?: string
  lastAt: Date
}

export interface StatsGaps {
  unanswered: Gap[]
  emptySearches: Gap[]
}

export type BlockState<T> = { status: 'loading' } | { status: 'error' } | { status: 'ready'; data: T }
