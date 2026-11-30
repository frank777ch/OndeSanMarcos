import { MapPin, Navigation } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Button } from '@/components/Button/Button'
import { useMapStore } from '@/features/map/store/useMapStore'
import { usePlacesStore } from '@/features/map/store/usePlacesStore'
import { useRouteStore } from '@/features/routing/store/useRouteStore'
import type { LocationResult } from '../types'

interface PlaceLinkCardProps {
  place: LocationResult
  /**
   * La pregunta pidió ir a este lugar (HU-46): la tarjeta suma «Cómo llegar». `originId` es el slug
   * del punto de partida que nombró la pregunta, si lo hubo.
   */
  route?: { originId: string | null }
}

/** Lugar nombrado por el asistente, con un botón que lleva al mapa. */
/** `place.id` es el slug con el que el asistente nombra el lugar. */
export function PlaceLinkCard({ place, route }: PlaceLinkCardProps) {
  const navigate = useNavigate()

  const openRoute = () => {
    const { bySlug } = usePlacesStore.getState()
    const destination = bySlug[place.id]
    if (!destination) return
    // Un origen que el mapa no conoce se trata como «sin origen» (RF-46.9).
    const origin = route?.originId ? bySlug[route.originId] : undefined
    useRouteStore.getState().openDialog(destination.id, 'chat', { originId: origin?.id ?? null })
    navigate('/mapa')
  }

  const openOnMap = () => {
    // El mapa se monta al entrar a /mapa y vuela solo hasta el lugar elegido.
    // El asistente nombra el lugar por su slug; el mapa lo elige por su id.
    const target = usePlacesStore.getState().bySlug[place.id]
    if (target) useMapStore.getState().selectPlace(target.id, 'other', 'chat')
    navigate('/mapa')
  }

  return (
    <div className="flex items-center gap-3 rounded-lg border border-border bg-bg p-3 shadow-sm">
      <span className="flex size-12 shrink-0 items-center justify-center rounded-md bg-surface" aria-hidden="true">
        <MapPin size={22} />
      </span>
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="font-medium">{place.name}</span>
        {place.schedule && (
          <span className="truncate text-sm text-muted" title={place.schedule}>
            {place.schedule}
          </span>
        )}
      </div>
      <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
        {route && (
          <Button size="sm" aria-label={`Cómo llegar: ${place.name}`} onClick={openRoute}>
            <Navigation size={16} aria-hidden="true" />
            Cómo llegar
          </Button>
        )}
        <Button variant="secondary" size="sm" aria-label={`Ver en el mapa: ${place.name}`} onClick={openOnMap}>
          Ver en el mapa
        </Button>
      </div>
    </div>
  )
}
