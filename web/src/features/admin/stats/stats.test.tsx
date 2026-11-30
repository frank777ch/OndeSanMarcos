import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { useAdminPlacesStore } from '@/features/admin/places/store/useAdminPlacesStore'
import { AdminStatsPage } from '@/pages/AdminStatsPage'
import { useStatsStore } from './store/useStatsStore'
import type { StatsActivity, StatsGaps, StatsRankings, StatsSummary } from './types'

const api = vi.hoisted(() => ({
  fetchStatsSummary: vi.fn(),
  fetchStatsActivity: vi.fn(),
  fetchStatsRankings: vi.fn(),
  fetchStatsGaps: vi.fn(),
}))
vi.mock('@/services/api/adminStatsApi', () => api)

const zeros = () => Array.from({ length: 7 }, () => Array(24).fill(0) as number[])

const SUMMARY: StatsSummary = {
  visits: { value: 120, previous: 100 },
  queries: { value: 40, previous: 50 },
  unansweredPct: { value: 25, previous: 20 },
  unanswered: { noInfo: 6, outOfScope: 3, error: 1 },
  routes: { value: 30, previous: 0 },
  placeViews: { value: 200, previous: 180 },
  emptySearchPct: { value: 10, previous: 15 },
}
const heat = zeros()
heat[0][9] = 12
const ACTIVITY: StatsActivity = {
  daily: [
    { date: '2026-11-02', visits: 20, queries: 8, routes: 4 },
    { date: '2026-11-03', visits: 25, queries: 5, routes: 6 },
  ],
  heatmapVisits: heat,
  heatmapQueries: zeros(),
}
const RANKINGS: StatsRankings = {
  placesViewed: [
    { placeId: 3, name: 'Biblioteca Central', count: 40, byOrigin: { map: 30, search: 10 }, byOriginKind: {} },
    { placeId: 5, name: 'Comedor', count: 20, byOrigin: { map: 20 }, byOriginKind: {} },
  ],
  routeDestinations: [{ placeId: 5, name: 'Comedor', count: 9, byOrigin: { place_card: 6, chat: 3 }, byOriginKind: { my_location: 6 } }],
  assistantPlaces: [{ placeId: 3, name: 'Biblioteca Central', count: 12, byOrigin: {}, byOriginKind: {} }],
  neverMentioned: [{ placeId: 8, name: 'Estadio' }],
  eventsViewed: [{ eventId: 1, title: 'Feria del Libro', count: 7 }],
}
const GAPS: StatsGaps = {
  unanswered: [
    { query: '¿cuánto cuesta un taxi?', count: 4, outcome: 'out_of_scope', lastAt: new Date('2026-11-03T15:00:00Z') },
    {
      query: '¿Y el de Letras?',
      count: 2,
      outcome: 'no_info',
      understood: 'horario de la biblioteca de Letras',
      lastAt: new Date('2026-11-03T16:00:00Z'),
    },
  ],
  emptySearches: [{ query: 'fotocopiadora', count: 6, lastAt: new Date('2026-11-03T15:00:00Z') }],
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/admin/estadisticas']}>
      <Routes>
        <Route path="/admin/estadisticas" element={<AdminStatsPage />} />
        <Route path="/admin/lugares" element={<p>Pantalla de lugares</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

const block = (name: string) => screen.getByRole('region', { name })

beforeEach(() => {
  api.fetchStatsSummary.mockReset().mockResolvedValue(SUMMARY)
  api.fetchStatsActivity.mockReset().mockResolvedValue(ACTIVITY)
  api.fetchStatsRankings.mockReset().mockResolvedValue(RANKINGS)
  api.fetchStatsGaps.mockReset().mockResolvedValue(GAPS)
  useStatsStore.setState({ days: 30 })
  useAdminPlacesStore.setState({ editRequest: null })
})

describe('AdminStatsPage', () => {
  it('RF-41.24: KPIs con su variación; el % sin respuesta que sube es peor', async () => {
    renderPage()
    const summary = await screen.findByRole('region', { name: 'Resumen' })
    expect(await within(summary).findByText('120')).toBeInTheDocument()
    const tile = (label: string) => within(summary).getByText(label).closest('div')!
    expect(within(tile('Visitas')).getByText(/\+20 %/).closest('[data-trend]')).toHaveAttribute('data-trend', 'better')
    expect(within(tile('Consultas al asistente')).getByText(/−20 %/).closest('[data-trend]')).toHaveAttribute('data-trend', 'worse')
    expect(within(tile('Sin respuesta')).getByText(/\+5 pts/).closest('[data-trend]')).toHaveAttribute('data-trend', 'worse')
    expect(within(tile('Búsquedas sin resultado')).getByText(/−5 pts/).closest('[data-trend]')).toHaveAttribute('data-trend', 'better')
    expect(within(tile('Rutas calculadas')).getByText('sin datos previos')).toBeInTheDocument()
    expect(within(summary).getByText(/Sin información 6 · Fuera de tema 3 · Error 1/)).toBeInTheDocument()
  })

  it('RF-41.23: el rango pide de nuevo todos los bloques', async () => {
    renderPage()
    await screen.findByText('Feria del Libro')
    expect(screen.getByRole('button', { name: '30 días' })).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(screen.getByRole('button', { name: '7 días' }))
    for (const fn of Object.values(api)) expect(fn).toHaveBeenCalledTimes(2)
    const [range] = api.fetchStatsGaps.mock.calls[1]
    const days = (Date.parse(range.to) - Date.parse(range.from)) / 86_400_000 + 1
    expect(days).toBe(7)
  })

  it('RF-41.25: gráfico diario con leyenda y vista de tabla', async () => {
    renderPage()
    const chart = await screen.findByRole('img', { name: /visitas, consultas y rutas por día/ })
    expect(chart.querySelectorAll('path[data-series]')).toHaveLength(3)
    const activity = block('Actividad por día')
    expect(within(within(activity).getByRole('list', { name: 'Leyenda' })).getAllByRole('listitem')).toHaveLength(3)
    await userEvent.click(within(activity).getByRole('button', { name: 'Ver tabla' }))
    const rows = within(within(activity).getByRole('table')).getAllByRole('row')
    expect(rows).toHaveLength(3)
    expect(rows[1]).toHaveTextContent(/20.*8.*4/)
  })

  it('RF-41.26: mapa de calor 7 × 24 con el valor de cada celda', async () => {
    renderPage()
    const heatmap = await screen.findByRole('table', { name: /Visitas por día de la semana y hora/ })
    expect(within(heatmap).getAllByRole('row')).toHaveLength(8)
    expect(within(heatmap).getByTitle('Lunes, 9:00–10:00 · 12 visitas')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Consultas' }))
    expect(screen.getByRole('table', { name: /Consultas por día de la semana y hora/ })).toBeInTheDocument()
  })

  it('RF-41.27: rankings con números y desglose; un lugar lleva a su edición', async () => {
    renderPage()
    const viewed = await screen.findByRole('region', { name: 'Lugares más vistos' })
    expect(await within(viewed).findByText('Mapa 30 · Búsqueda 10')).toBeInTheDocument()
    expect(within(viewed).getByText('40')).toBeInTheDocument()
    expect(within(block('Destinos de ruta')).getByText('Ficha 6 · Asistente 3 — Desde mi ubicación 6')).toBeInTheDocument()
    expect(within(block('Lugares que menciona el asistente')).getByRole('button', { name: 'Editar Estadio' })).toBeInTheDocument()
    expect(within(block('Eventos más vistos')).getByText('Feria del Libro')).toBeInTheDocument()

    await userEvent.click(within(viewed).getByRole('button', { name: 'Editar Comedor' }))
    expect(useAdminPlacesStore.getState().editRequest).toBe(5)
    expect(screen.getByText('Pantalla de lugares')).toBeInTheDocument()
  })

  it('RF-41.28: tablas de preguntas sin respuesta y búsquedas sin resultado', async () => {
    renderPage()
    const questions = await screen.findByRole('table', { name: 'Preguntas sin respuesta' })
    expect(within(questions).getByRole('row', { name: /taxi.*4.*Fuera de tema/ })).toBeInTheDocument()
    const searches = screen.getByRole('table', { name: 'Búsquedas sin resultado' })
    expect(within(searches).getByRole('row', { name: /fotocopiadora.*6/ })).toBeInTheDocument()
    expect(within(searches).queryByText('Resultado')).not.toBeInTheDocument()
  })

  it('RF-42.15: una pregunta de seguimiento muestra cómo se entendió', async () => {
    renderPage()
    const questions = await screen.findByRole('table', { name: 'Preguntas sin respuesta' })
    const row = within(questions).getByRole('row', { name: /¿Y el de Letras\?/ })
    expect(row).toHaveTextContent('Entendida como: horario de la biblioteca de Letras')
    expect(within(questions).getByRole('row', { name: /taxi/ })).not.toHaveTextContent('Entendida como')
  })

  it('RF-41.29: un bloque con error no rompe los demás y se puede reintentar', async () => {
    api.fetchStatsRankings.mockRejectedValueOnce(new Error('500'))
    renderPage()
    const viewed = await screen.findByRole('region', { name: 'Lugares más vistos' })
    expect(await within(viewed).findByRole('alert')).toHaveTextContent('No pudimos cargar este bloque')
    expect(await within(block('Resumen')).findByText('120')).toBeInTheDocument()
    expect(within(block('Preguntas sin respuesta')).getByRole('table')).toBeInTheDocument()
    await act(() => userEvent.click(within(viewed).getByRole('button', { name: 'Reintentar' })))
    expect(await within(block('Lugares más vistos')).findByText('Biblioteca Central')).toBeInTheDocument()
  })

  it('RF-41.29: sin datos en el periodo lo dice en cada bloque', async () => {
    api.fetchStatsActivity.mockResolvedValue({ ...ACTIVITY, daily: [{ date: '2026-11-02', visits: 0, queries: 0, routes: 0 }] })
    api.fetchStatsRankings.mockResolvedValue({ placesViewed: [], routeDestinations: [], assistantPlaces: [], neverMentioned: [], eventsViewed: [] })
    api.fetchStatsGaps.mockResolvedValue({ unanswered: [], emptySearches: [] })
    renderPage()
    expect(await within(block('Eventos más vistos')).findByText('Sin datos en este periodo.')).toBeInTheDocument()
    expect(within(block('Actividad por día')).getByText('Sin datos en este periodo.')).toBeInTheDocument()
    expect(within(block('Búsquedas sin resultado')).getByText('Sin datos en este periodo.')).toBeInTheDocument()
  })
})
