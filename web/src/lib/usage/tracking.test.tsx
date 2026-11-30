/** Qué registra la web para el panel de estadísticas (HU-41, RF-41.1 a 41.4). */
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { PlaceLinkCard } from '@/features/chat/components/PlaceLinkCard'
import { useEventsStore } from '@/features/events/store/useEventsStore'
import type { CampusEvent } from '@/features/events/types'
import { PlaceCard } from '@/features/map/components/PlaceCard'
import { PlaceSearch, SEARCH_TRACK_IDLE_MS } from '@/features/map/components/PlaceSearch'
import { useMapStore } from '@/features/map/store/useMapStore'
import { useRouteStore } from '@/features/routing/store/useRouteStore'
import { useLocationStore } from '@/features/map/store/useLocationStore'
import { idOf, seedPlaces } from '@/test/fixtures/places'
import { track } from './track'

vi.mock('./track', async (importOriginal) => ({ ...(await importOriginal<object>()), track: vi.fn() }))

const tracked = () => vi.mocked(track).mock.calls.map((c) => c[0])
const HOUR = 3_600_000
const event = (id: number, placeId: number): CampusEvent => ({
  id,
  slug: `e-${id}`,
  title: `Evento ${id}`,
  startsAt: new Date(Date.now() + 24 * HOUR),
  placeId,
  category: 'otro',
  status: 'scheduled',
  modality: 'in_person',
})

beforeEach(() => {
  vi.mocked(track).mockClear()
  seedPlaces()
  useMapStore.setState({ activeCategory: null, eventsMode: false, selectedPlaceId: null, selectionOrigin: null })
  useEventsStore.setState({ status: 'ready', events: [] })
})

describe('RF-41.1: fichas de lugar', () => {
  it('registra el origen: mapa, otro y el que se indique', () => {
    const { selectPlace, clearSelection } = useMapStore.getState()
    selectPlace(idOf('fisi'), 'map')
    selectPlace(idOf('puerta-3'))
    selectPlace(idOf('biblioteca-central'), 'other', 'chat')
    clearSelection()
    expect(tracked()).toEqual([
      { kind: 'place_view', place_id: idOf('fisi'), origin: 'map' },
      { kind: 'place_view', place_id: idOf('puerta-3'), origin: 'other' },
      { kind: 'place_view', place_id: idOf('biblioteca-central'), origin: 'chat' },
    ])
  })

  it('volver a elegir el lugar abierto o uno desconocido no cuenta', () => {
    const { selectPlace } = useMapStore.getState()
    selectPlace(idOf('fisi'), 'map')
    selectPlace(idOf('fisi'), 'map')
    selectPlace(999_999, 'map')
    expect(tracked()).toHaveLength(1)
  })

  it('«Ver en el mapa» del asistente cuenta con origen chat', async () => {
    render(
      <MemoryRouter>
        <PlaceLinkCard place={{ id: 'biblioteca-central', name: 'Biblioteca Central' }} />
      </MemoryRouter>,
    )
    await userEvent.click(screen.getByRole('button', { name: /Ver en el mapa/ }))
    expect(tracked()).toEqual([{ kind: 'place_view', place_id: idOf('biblioteca-central'), origin: 'chat' }])
  })
})

describe('RF-41.2: búsquedas', () => {
  const box = () => screen.getByRole('combobox', { name: 'Buscar un lugar' })

  it('cuenta una búsqueda tras 1 s sin escribir, con su número de resultados', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      render(<PlaceSearch />)
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
      await user.type(box(), 'psicolog')
      expect(tracked()).toEqual([])
      await act(() => vi.advanceTimersByTimeAsync(SEARCH_TRACK_IDLE_MS))
      expect(tracked()).toEqual([{ kind: 'search', query: 'psicolog', result_count: 1 }])
      // El mismo texto no se cuenta dos veces.
      await act(() => vi.advanceTimersByTimeAsync(SEARCH_TRACK_IDLE_MS * 3))
      expect(tracked()).toHaveLength(1)
    } finally {
      vi.useRealTimers()
    }
  })

  it('una búsqueda sin resultados cuenta con 0', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      render(<PlaceSearch />)
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
      await user.type(box(), 'fotocopiadora')
      await act(() => vi.advanceTimersByTimeAsync(SEARCH_TRACK_IDLE_MS))
      expect(tracked()).toEqual([{ kind: 'search', query: 'fotocopiadora', result_count: 0 }])
    } finally {
      vi.useRealTimers()
    }
  })

  it('elegir un resultado cuenta la búsqueda con el lugar y la ficha con origen búsqueda', async () => {
    render(<PlaceSearch />)
    await userEvent.type(box(), 'psicolog')
    await userEvent.click(screen.getByRole('option', { name: /Facultad de Psicología/ }))
    const id = idOf('facultad-de-psicologia')
    expect(tracked()).toEqual([
      { kind: 'search', query: 'psicolog', result_count: 1, place_id: id },
      { kind: 'place_view', place_id: id, origin: 'search' },
    ])
  })

  it('el nombre que muestra el campo al tocar el mapa no cuenta como búsqueda', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      render(<PlaceSearch />)
      act(() => useMapStore.getState().selectPlace(idOf('fisi'), 'map'))
      await act(() => vi.advanceTimersByTimeAsync(SEARCH_TRACK_IDLE_MS * 2))
      expect(tracked().filter((e) => e.kind === 'search')).toEqual([])
    } finally {
      vi.useRealTimers()
    }
  })
})

describe('RF-41.3: rutas', () => {
  const place = (slug: string) => ({ kind: 'place' as const, placeId: idOf(slug) })

  beforeEach(() => {
    vi.useFakeTimers()
    useRouteStore.setState({ open: false, origin: null, destination: null, status: 'idle', result: null, activeRoute: null, notice: null })
    useLocationStore.setState({ permission: 'granted', position: null, locating: false })
  })
  afterEach(() => vi.useRealTimers())

  it('desde la ficha, con un lugar de origen', async () => {
    const s = useRouteStore.getState()
    s.openDialog(idOf('fisi'), 'place_card')
    s.setOrigin(place('biblioteca-central'))
    await vi.advanceTimersByTimeAsync(1)
    useRouteStore.getState().startRoute()
    expect(tracked()).toEqual([{ kind: 'route_request', place_id: idOf('fisi'), origin: 'place_card', origin_kind: 'place' }])
  })

  it('RF-46.15: desde el chat, con el origen que nombró la pregunta', async () => {
    useRouteStore.getState().openDialog(idOf('fisi'), 'chat', { originId: idOf('biblioteca-central') })
    await vi.advanceTimersByTimeAsync(1)
    useRouteStore.getState().startRoute()
    expect(tracked()).toEqual([{ kind: 'route_request', place_id: idOf('fisi'), origin: 'chat', origin_kind: 'place' }])
  })

  it('desde el planificador, con «Mi ubicación»', async () => {
    const s = useRouteStore.getState()
    s.openDialog()
    s.setDestination(place('fisi'))
    s.setOrigin({ kind: 'my-location', coordinates: [-77.0845, -12.0565] })
    await vi.advanceTimersByTimeAsync(1)
    useRouteStore.getState().startRoute()
    const routes = tracked().filter((e) => e.kind === 'route_request')
    expect(routes).toEqual([{ kind: 'route_request', place_id: idOf('fisi'), origin: 'planner', origin_kind: 'my_location' }])
  })

  it('sin ruta válida no cuenta nada', () => {
    useRouteStore.getState().openDialog(idOf('fisi'))
    useRouteStore.getState().startRoute()
    expect(tracked()).toEqual([])
  })
})

describe('RF-41.4: eventos en la ficha', () => {
  it('cuenta cada evento una vez por apertura de la ficha', () => {
    const fisi = idOf('fisi')
    useEventsStore.setState({ status: 'ready', events: [event(1, fisi), event(2, fisi), event(3, idOf('puerta-3'))] })
    render(<PlaceCard />)
    act(() => useMapStore.getState().selectPlace(fisi, 'map'))
    const views = () => tracked().filter((e) => e.kind === 'event_view')
    expect(views()).toEqual([
      { kind: 'event_view', event_id: 1 },
      { kind: 'event_view', event_id: 2 },
    ])
    act(() => useEventsStore.setState({ events: [...useEventsStore.getState().events] }))
    expect(views()).toHaveLength(2)
    act(() => useMapStore.getState().clearSelection())
    act(() => useMapStore.getState().selectPlace(fisi, 'map'))
    expect(views()).toHaveLength(4)
  })

  it('un evento que llega con la ficha abierta también cuenta', () => {
    const fisi = idOf('fisi')
    render(<PlaceCard />)
    act(() => useMapStore.getState().selectPlace(fisi, 'map'))
    act(() => useEventsStore.setState({ events: [event(7, fisi)] }))
    expect(tracked().filter((e) => e.kind === 'event_view')).toEqual([{ kind: 'event_view', event_id: 7 }])
  })
})
