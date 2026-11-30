import { usePlacesStore } from '@/features/map/store/usePlacesStore'
import type { ChatRoute, LocationResult } from '../types'
import { PlaceLinkCard } from './PlaceLinkCard'

interface AssistantMessageProps {
  text: string
  places: LocationResult[]
  /** Ruta que pidió la pregunta: solo la tarjeta del destino ofrece «Cómo llegar» (HU-46). */
  route?: ChatRoute | null
  /** `streaming`: se está escribiendo; `incomplete`: se cortó a mitad (HU-43). */
  state?: 'streaming' | 'incomplete'
}

export function AssistantMessage({ text, places, route, state }: AssistantMessageProps) {
  // Un lugar que el mapa no conoce no tiene a dónde llevar (RF-05.18). Se filtra al mostrar, no al
  // recibir la respuesta: si los lugares terminan de cargar después, la tarjeta aparece (RF-28.14).
  const known = usePlacesStore((s) => s.bySlug)
  const visible = places.filter((place) => place.id in known)
  return (
    <div className="flex flex-col gap-3">
      <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">
        {text}
        {state === 'incomplete' && <span className="text-muted"> … (respuesta incompleta)</span>}
      </p>
      {/* Las tarjetas llegan con la respuesta completa (RF-43.3). */}
      {!state && visible.length > 0 && (
        <ul className="flex flex-col gap-2">
          {visible.map((place) => (
            <li key={place.id}>
              <PlaceLinkCard
                place={place}
                route={route && route.destinationId === place.id ? { originId: route.originId } : undefined}
              />
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
