import type { Gap, Kpi, PlaceCount, StatsActivity, StatsGaps, StatsRankings, StatsSummary } from '@/features/admin/stats/types'
import { adminClient } from './adminClient'

/** Rango en días de Lima, ambos incluidos (`YYYY-MM-DD`). */
export interface StatsRange {
  from: string
  to: string
}

type Raw = Record<string, unknown>

const qs = (r: StatsRange) => `?from=${r.from}&to=${r.to}`
const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : 0)
const kpi = (v: unknown): Kpi => ({ value: num((v as Raw)?.value), previous: num((v as Raw)?.previous) })
const list = (v: unknown): Raw[] => (Array.isArray(v) ? (v as Raw[]) : [])
const counts = (v: unknown): Record<string, number> =>
  v && typeof v === 'object' ? Object.fromEntries(Object.entries(v as Raw).map(([k, n]) => [k, num(n)])) : {}
const grid = (v: unknown): number[][] =>
  Array.from({ length: 7 }, (_, d) => Array.from({ length: 24 }, (_, h) => num((v as unknown[][] | undefined)?.[d]?.[h])))

const placeCount = (r: Raw): PlaceCount => ({
  placeId: num(r.place_id),
  name: String(r.name ?? ''),
  count: num(r.count),
  byOrigin: counts(r.by_origin),
  byOriginKind: counts(r.by_origin_kind),
})

const gap = (r: Raw): Gap => ({
  query: String(r.query ?? ''),
  count: num(r.count),
  ...(typeof r.outcome === 'string' ? { outcome: r.outcome } : {}),
  ...(typeof r.understood_query === 'string' && r.understood_query ? { understood: r.understood_query } : {}),
  lastAt: new Date(String(r.last_at)),
})

/** `GET /api/admin/stats/summary` (RF-41.13). */
export async function fetchStatsSummary(range: StatsRange): Promise<StatsSummary> {
  const r = await adminClient.get<Raw>(`/api/admin/stats/summary${qs(range)}`)
  const u = (r.unanswered ?? {}) as Raw
  return {
    visits: kpi(r.visits),
    queries: kpi(r.queries),
    unansweredPct: kpi(r.unanswered_pct),
    unanswered: { noInfo: num(u.no_info), outOfScope: num(u.out_of_scope), error: num(u.error) },
    routes: kpi(r.routes),
    placeViews: kpi(r.place_views),
    emptySearchPct: kpi(r.searches_without_results_pct),
  }
}

/** `GET /api/admin/stats/activity` (RF-41.14, 41.15). */
export async function fetchStatsActivity(range: StatsRange): Promise<StatsActivity> {
  const r = await adminClient.get<Raw>(`/api/admin/stats/activity${qs(range)}`)
  return {
    daily: list(r.daily).map((d) => ({ date: String(d.date), visits: num(d.visits), queries: num(d.queries), routes: num(d.routes) })),
    heatmapVisits: grid(r.heatmap_visits),
    heatmapQueries: grid(r.heatmap_queries),
  }
}

/** `GET /api/admin/stats/rankings` (RF-41.16 a 41.19). */
export async function fetchStatsRankings(range: StatsRange): Promise<StatsRankings> {
  const r = await adminClient.get<Raw>(`/api/admin/stats/rankings${qs(range)}`)
  return {
    placesViewed: list(r.places_viewed).map(placeCount),
    routeDestinations: list(r.route_destinations).map(placeCount),
    assistantPlaces: list(r.assistant_places).map(placeCount),
    neverMentioned: list(r.never_mentioned).map((p) => ({ placeId: num(p.place_id), name: String(p.name ?? '') })),
    eventsViewed: list(r.events_viewed).map((e) => ({ eventId: num(e.event_id), title: String(e.title ?? ''), count: num(e.count) })),
  }
}

/** `GET /api/admin/stats/gaps` (RF-41.20). */
export async function fetchStatsGaps(range: StatsRange): Promise<StatsGaps> {
  const r = await adminClient.get<Raw>(`/api/admin/stats/gaps${qs(range)}`)
  return { unanswered: list(r.unanswered).map(gap), emptySearches: list(r.searches_without_results).map(gap) }
}
