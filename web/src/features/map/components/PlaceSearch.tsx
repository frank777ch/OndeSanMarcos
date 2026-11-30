import { useCallback, useEffect, useRef, useState } from 'react'
import type { Place } from '../types'
import { useMapStore } from '../store/useMapStore'
import { usePlacesStore } from '../store/usePlacesStore'
import { MIN_QUERY_LENGTH, normalizeText } from '../utils/search'
import { track } from '@/lib/usage/track'
import { PlaceCombobox } from './PlaceCombobox'

/** Tiempo sin escribir tras el que una búsqueda cuenta para las estadísticas (HU-41, RF-41.2). */
export const SEARCH_TRACK_IDLE_MS = 1_000

/** Buscador del mapa: elegir un resultado selecciona el lugar (y abre su ficha). */
export function PlaceSearch() {
  const inputRef = useRef<HTMLInputElement>(null)
  const selectPlace = useMapStore((s) => s.selectPlace)
  const clearSelection = useMapStore((s) => s.clearSelection)
  const selectedPlaceId = useMapStore((s) => s.selectedPlaceId)
  const status = usePlacesStore((s) => s.status)
  const byId = usePlacesStore((s) => s.byId)

  // Si el mapa se abre con un lugar ya elegido (desde el chat), el campo ya lo muestra.
  const [query, setQuery] = useState(() => (selectedPlaceId ? byId[selectedPlaceId]?.name : undefined) ?? '')

  // El campo sigue a la selección: muestra el nombre del lugar elegido (también
  // al tocar un punto del mapa) y se vacía cuando la ficha se cierra.
  const [syncedId, setSyncedId] = useState(selectedPlaceId)
  if (syncedId !== selectedPlaceId) {
    setSyncedId(selectedPlaceId)
    setQuery((selectedPlaceId ? byId[selectedPlaceId]?.name : undefined) ?? '')
  }

  // Registro de búsquedas (RF-41.2): tras 1 s sin escribir o al elegir, sin repetir el mismo texto
  // y sin contar el nombre que el campo muestra porque ya hay un lugar elegido.
  const resultCount = useRef(0)
  const lastTracked = useRef('')
  const onResultsChange = useCallback((count: number) => {
    resultCount.current = count
  }, [])
  const selectedName = selectedPlaceId ? byId[selectedPlaceId]?.name : undefined
  const trackSearch = useCallback((text: string, placeId?: number) => {
    const normalized = normalizeText(text)
    if (normalized.length < MIN_QUERY_LENGTH || normalized === lastTracked.current) return
    lastTracked.current = normalized
    track({ kind: 'search', query: text.trim(), result_count: resultCount.current, ...(placeId ? { place_id: placeId } : {}) })
  }, [])
  useEffect(() => {
    if (selectedName !== undefined && normalizeText(query) === normalizeText(selectedName)) return
    const timer = setTimeout(() => trackSearch(query), SEARCH_TRACK_IDLE_MS)
    return () => clearTimeout(timer)
  }, [query, selectedName, trackSearch])

  const choose = (place: Place) => {
    trackSearch(query, place.id)
    selectPlace(place.id, 'other', 'search')
    setQuery(place.name)
  }

  const clear = () => {
    setQuery('')
    clearSelection()
    inputRef.current?.focus()
  }

  return (
    <PlaceCombobox
      label="Buscar un lugar"
      value={query}
      onValueChange={setQuery}
      onChoose={choose}
      onClear={clear}
      onResultsChange={onResultsChange}
      inputRef={inputRef}
      // Hasta que carguen los lugares no hay nada que buscar (RF-28.3).
      disabled={status !== 'ready'}
    />
  )
}
