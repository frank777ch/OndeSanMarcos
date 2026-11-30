import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { useMapStore } from '@/features/map/store/useMapStore'
import { useLocationStore } from '@/features/map/store/useLocationStore'
import { useRouteStore } from '@/features/routing/store/useRouteStore'
import { PlaceLinkCard } from './PlaceLinkCard'
import { seedPlaces, idOf, catId } from '@/test/fixtures/places'

const library = {
  id: 'biblioteca-central',
  name: 'Biblioteca Central Pedro Zulen',
  schedule: 'Lun–Sáb 8:00–20:00',
}

function renderCard(route?: { originId: string | null }) {
  const router = createMemoryRouter(
    [
      { path: '/asistente', element: <PlaceLinkCard place={library} route={route} /> },
      { path: '/mapa', element: <p>pantalla del mapa</p> },
    ],
    { initialEntries: ['/asistente'] },
  )
  render(<RouterProvider router={router} />)
  return router
}

describe('PlaceLinkCard', () => {
  beforeEach(() => {
    seedPlaces()
    useMapStore.setState({ activeCategory: null, selectedPlaceId: null, selectionOrigin: null })
  })

  it('RF-05.16: muestra el nombre y el horario', () => {
    renderCard()
    expect(screen.getByText('Biblioteca Central Pedro Zulen')).toBeInTheDocument()
    expect(screen.getByText('Lun–Sáb 8:00–20:00')).toBeInTheDocument()
  })

  it('RF-05.16: sin horario no muestra esa línea', () => {
    const router = createMemoryRouter([
      { path: '/', element: <PlaceLinkCard place={{ id: 'fisi', name: 'FISI' }} /> },
    ])
    render(<RouterProvider router={router} />)
    expect(screen.getByText('FISI')).toBeInTheDocument()
    expect(screen.queryByText(/Lun/)).not.toBeInTheDocument()
  })

  it('RF-05.27: el botón dice a qué lugar lleva', () => {
    renderCard()
    expect(
      screen.getByRole('button', { name: 'Ver en el mapa: Biblioteca Central Pedro Zulen' }),
    ).toBeInTheDocument()
  })

  it('RF-05.19: elige el lugar con origen «other» y navega a /mapa', async () => {
    const router = renderCard()
    await userEvent.click(screen.getByRole('button', { name: /Ver en el mapa/ }))
    expect(useMapStore.getState().selectedPlaceId).toBe(idOf('biblioteca-central'))
    expect(useMapStore.getState().selectionOrigin).toBe('other')
    expect(router.state.location.pathname).toBe('/mapa')
    expect(screen.getByText('pantalla del mapa')).toBeInTheDocument()
  })

  it('RF-05.22: quita el filtro de categoría que ocultaría el lugar', async () => {
    useMapStore.setState({ activeCategory: catId('puertas') })
    renderCard()
    await userEvent.click(screen.getByRole('button', { name: /Ver en el mapa/ }))
    expect(useMapStore.getState().activeCategory).toBeNull()
  })

  it('RF-05.19: si el lugar ya estaba elegido desde el mapa, pasa a origen «other»', async () => {
    useMapStore.getState().selectPlace(idOf('biblioteca-central'), 'map')
    renderCard()
    await userEvent.click(screen.getByRole('button', { name: /Ver en el mapa/ }))
    expect(useMapStore.getState().selectionOrigin).toBe('other')
  })

  describe('«Cómo llegar» (HU-46)', () => {
    beforeEach(() => {
      useRouteStore.setState({ open: false, origin: null, destination: null, status: 'idle', result: null, notice: null })
      useLocationStore.setState({ permission: 'prompt' })
    })

    it('RF-46.6: sin ruta solo está «Ver en el mapa»', () => {
      renderCard()
      expect(screen.queryByRole('button', { name: /Cómo llegar/ })).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: /Ver en el mapa/ })).toBeInTheDocument()
    })

    it('RF-46.6, 46.7: con ruta abre el diálogo con el destino y va al mapa', async () => {
      const router = renderCard({ originId: null })
      expect(screen.getByRole('button', { name: /Ver en el mapa/ })).toBeInTheDocument()
      await userEvent.click(screen.getByRole('button', { name: 'Cómo llegar: Biblioteca Central Pedro Zulen' }))
      const s = useRouteStore.getState()
      expect(s.open).toBe(true)
      expect(s.source).toBe('chat')
      expect(s.destination).toEqual({ kind: 'place', placeId: idOf('biblioteca-central') })
      expect(s.origin).toBeNull()
      expect(router.state.location.pathname).toBe('/mapa')
    })

    it('RF-46.8: pasa el origen que nombró la pregunta', async () => {
      renderCard({ originId: 'fisi' })
      await userEvent.click(screen.getByRole('button', { name: /Cómo llegar/ }))
      expect(useRouteStore.getState().origin).toEqual({ kind: 'place', placeId: idOf('fisi') })
    })

    it('RF-46.9: un origen que el mapa no conoce se trata como sin origen', async () => {
      renderCard({ originId: 'no-existe' })
      await userEvent.click(screen.getByRole('button', { name: /Cómo llegar/ }))
      expect(useRouteStore.getState().origin).toBeNull()
    })
  })
})
