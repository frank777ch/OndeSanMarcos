import { fetchStatsActivity, fetchStatsGaps, fetchStatsRankings, fetchStatsSummary } from './adminStatsApi'

const get = vi.hoisted(() => vi.fn())
vi.mock('./adminClient', () => ({ adminClient: { get } }))

const range = { from: '2026-11-01', to: '2026-11-30' }
beforeEach(() => get.mockReset())

describe('adminStatsApi (RF-41.11)', () => {
  it('resumen: pide el rango y pasa a camelCase', async () => {
    get.mockResolvedValue({
      visits: { value: 3, previous: 1 }, queries: { value: 2, previous: 0 }, unanswered_pct: { value: 50, previous: 0 },
      unanswered: { no_info: 1, out_of_scope: 0, error: 0 }, routes: { value: 1, previous: 0 },
      place_views: { value: 4, previous: 2 }, searches_without_results_pct: { value: 25, previous: 0 },
    })
    const s = await fetchStatsSummary(range)
    expect(get).toHaveBeenCalledWith('/api/admin/stats/summary?from=2026-11-01&to=2026-11-30')
    expect(s.unansweredPct).toEqual({ value: 50, previous: 0 })
    expect(s.unanswered).toEqual({ noInfo: 1, outOfScope: 0, error: 0 })
    expect(s.emptySearchPct.value).toBe(25)
  })

  it('actividad: la matriz siempre es 7 × 24', async () => {
    get.mockResolvedValue({ daily: [{ date: '2026-11-01', visits: 1, queries: 2, routes: 3 }], heatmap_visits: [[1]], heatmap_queries: null })
    const a = await fetchStatsActivity(range)
    expect(a.daily).toEqual([{ date: '2026-11-01', visits: 1, queries: 2, routes: 3 }])
    expect(a.heatmapVisits).toHaveLength(7)
    expect(a.heatmapVisits[0]).toHaveLength(24)
    expect(a.heatmapVisits[0][0]).toBe(1)
    expect(a.heatmapQueries.flat().every((n) => n === 0)).toBe(true)
  })

  it('rankings y huecos', async () => {
    get.mockResolvedValueOnce({
      places_viewed: [{ place_id: 3, name: 'Biblioteca', count: 2, by_origin: { map: 2 } }],
      route_destinations: [], assistant_places: [], never_mentioned: [{ place_id: 8, name: 'Estadio' }],
      events_viewed: [{ event_id: 1, title: 'Feria', count: 1 }],
    })
    const r = await fetchStatsRankings(range)
    expect(r.placesViewed[0]).toEqual({ placeId: 3, name: 'Biblioteca', count: 2, byOrigin: { map: 2 }, byOriginKind: {} })
    expect(r.neverMentioned).toEqual([{ placeId: 8, name: 'Estadio' }])
    expect(r.eventsViewed).toEqual([{ eventId: 1, title: 'Feria', count: 1 }])

    get.mockResolvedValueOnce({
      unanswered: [
        { query: 'taxi', count: 2, outcome: 'out_of_scope', understood_query: null, last_at: '2026-11-03T15:00:00Z' },
        { query: '¿y eso?', count: 1, outcome: 'no_info', understood_query: 'horario del comedor', last_at: '2026-11-03T15:00:00Z' },
      ],
      searches_without_results: [{ query: 'fotocopiadora', count: 1, last_at: '2026-11-03T15:00:00Z' }],
    })
    const g = await fetchStatsGaps(range)
    expect(g.unanswered[0].outcome).toBe('out_of_scope')
    expect(g.unanswered[0].lastAt.toISOString()).toBe('2026-11-03T15:00:00.000Z')
    // RF-42.15: la pregunta entendida, solo cuando existe.
    expect(g.unanswered[0]).not.toHaveProperty('understood')
    expect(g.unanswered[1].understood).toBe('horario del comedor')
    expect(g.emptySearches[0]).not.toHaveProperty('outcome')
  })
})
