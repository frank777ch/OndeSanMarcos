import { useEffect, useId, useRef, useState } from 'react'
import { Route, X } from 'lucide-react'
import { Button } from '@/components/Button/Button'
import { IconButton } from '@/components/IconButton/IconButton'
import { useRouteStore } from '@/features/routing/store/useRouteStore'
import { groupByPlace, useUpcomingEvents } from '@/features/events/store/useEventsStore'
import { EVENT_STATUS_LABELS, formatEventWhen } from '@/features/events/utils/eventTime'
import { useMapActive } from '../MapActiveContext'
import { useMapStore } from '../store/useMapStore'
import { usePlacesStore } from '../store/usePlacesStore'
import { track } from '@/lib/usage/track'

/** Solo se enlazan direcciones http(s): el dato lo escribe un administrador y no debe llegar un `javascript:` a un `href`. */
function isHttpUrl(value: string): boolean {
  try {
    const { protocol } = new URL(value)
    return protocol === 'http:' || protocol === 'https:'
  } catch {
    return false
  }
}

/** Portada del lugar. Si falla la carga (p. ej. el almacén de imágenes está apagado) no deja ni el icono roto. */
function Cover({ url }: { url: string }) {
  const [failed, setFailed] = useState(false)
  if (failed) return null
  return <img src={url} alt="" onError={() => setFailed(true)} className="h-32 w-24 shrink-0 rounded-md object-cover" />
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-4 border-t border-border pt-3 text-sm">
      <h3 className="mb-1 font-body text-xs font-bold tracking-wider text-muted uppercase">{title}</h3>
      {children}
    </section>
  )
}

function List({ items }: { items: string[] }) {
  return (
    <ul className="m-0 list-disc pl-5">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  )
}

/** Ficha del lugar elegido. Se muestra mientras haya un lugar seleccionado. */
export function PlaceCard() {
  const titleId = useId()
  const closeRef = useRef<HTMLButtonElement>(null)
  const selectedPlaceId = useMapStore((s) => s.selectedPlaceId)
  const clearSelection = useMapStore((s) => s.clearSelection)
  const place = usePlacesStore((s) => (selectedPlaceId ? s.byId[selectedPlaceId] : undefined)) ?? null
  const upcoming = useUpcomingEvents()
  const placeEvents = (selectedPlaceId ? groupByPlace(upcoming).get(selectedPlaceId) : undefined) ?? []
  const categoryLabel = usePlacesStore((s) => s.categories.find((c) => c.id === place?.category)?.label)
  const isOpen = place !== null
  const active = useMapActive()

  // Cada evento que muestra la ficha cuenta una vez por apertura (HU-41, RF-41.4). Los eventos pueden
  // llegar después de abrirla; por eso se recuerda cuáles ya se contaron para este lugar.
  const eventIds = placeEvents.map((e) => e.id).join(',')
  const seenEvents = useRef<{ placeId: number | null; ids: Set<number> }>({ placeId: null, ids: new Set() })
  useEffect(() => {
    if (seenEvents.current.placeId !== selectedPlaceId) seenEvents.current = { placeId: selectedPlaceId, ids: new Set() }
    if (!selectedPlaceId || !eventIds) return
    for (const id of eventIds.split(',').map(Number)) {
      if (seenEvents.current.ids.has(id)) continue
      seenEvents.current.ids.add(id)
      track({ kind: 'event_view', event_id: id })
    }
  }, [selectedPlaceId, eventIds])

  // Foco: al abrir va a «Cerrar»; al cerrar vuelve a donde estaba.
  useEffect(() => {
    if (!isOpen) return
    const previous = document.activeElement
    closeRef.current?.focus()
    return () => {
      if (previous instanceof HTMLElement && document.contains(previous)) previous.focus()
    }
  }, [isOpen])

  // Esc cierra la ficha.
  useEffect(() => {
    if (!isOpen || !active) return
    const onKeyDown = (e: KeyboardEvent) => {
      // Con un diálogo modal encima (planificar ruta), Esc es suyo: la ficha sigue abierta.
      if (e.key === 'Escape' && !document.querySelector('[aria-modal="true"]')) clearSelection()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [isOpen, active, clearSelection])

  if (!place) return null

  const contact = [
    place.phone && `Teléfono: ${place.phone}`,
    place.annex && `Anexo: ${place.annex}`,
    place.email && `Correo: ${place.email}`,
  ].filter(Boolean) as string[]
  const website = place.website ?? null

  return (
    <aside role="dialog" aria-labelledby={titleId} className="mt-auto flex min-h-0 w-[min(24rem,100%)] flex-[0_1_auto] flex-col overflow-hidden rounded-lg border border-border bg-bg shadow-lg">
      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-4 [scrollbar-gutter:stable]">
      <div className="flex gap-4">
        {/* `key` reinicia el estado de error al cambiar de lugar. Sin imagen no se muestra nada. */}
        {place.imageUrl && <Cover key={place.imageUrl} url={place.imageUrl} />}
        <header className="flex min-w-0 flex-1 items-start justify-between gap-2">
          <div>
            <h2 className="text-lg leading-snug">
              {/* La etiqueta del diálogo es solo el nombre (RF-12.16); la sigla (RF-12.19) queda fuera de ella. */}
              <span id={titleId}>{place.name}</span>
              {place.shortName && <span className="font-body text-sm font-normal text-muted"> · {place.shortName}</span>}
            </h2>
            <p className="text-sm text-muted">{categoryLabel}</p>
          </div>
          <IconButton ref={closeRef} label="Cerrar" onClick={clearSelection}>
            <X size={18} />
          </IconButton>
        </header>
      </div>

      <Button
        size="sm"
        fullWidth
        className="mt-3"
        icon={<Route size={16} aria-hidden="true" />}
        onClick={() => useRouteStore.getState().openDialog(place.id, 'place_card')}
      >
        Cómo llegar
      </Button>

      {placeEvents.length > 0 && (
        <Section title="Próximos eventos">
          <ul className="m-0 flex list-none flex-col gap-3 p-0">
            {placeEvents.map((e) => (
              <li key={e.id}>
                <p className="font-medium">{e.title}</p>
                <p className="text-muted">{formatEventWhen(e)}</p>
                {e.locationDetail && <p className="text-muted">{e.locationDetail}</p>}
                {e.status !== 'scheduled' && (
                  <p className="font-medium text-danger">
                    {EVENT_STATUS_LABELS[e.status]}
                    {e.statusNote ? `: ${e.statusNote}` : ''}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}

      {place.schedule && (
        <Section title="Horario">
          <p>{place.schedule}</p>
        </Section>
      )}
      {place.detailedSchedule && (
        <Section title="Horario detallado">
          <List items={place.detailedSchedule} />
        </Section>
      )}
      {place.description && (
        <Section title="Acerca de este lugar">
          <p>{place.description}</p>
        </Section>
      )}
      {place.usage && (
        <Section title="Uso">
          <p>{place.usage}</p>
        </Section>
      )}
      {place.accessHint && (
        <Section title="Cómo encontrarlo">
          <p>{place.accessHint}</p>
        </Section>
      )}
      {(contact.length > 0 || website) && (
        <Section title="Contacto">
          {contact.map((line) => (
            <p key={line}>{line}</p>
          ))}
          {website && (
            <p>
              Web:{' '}
              {isHttpUrl(website) ? (
                <a href={website} target="_blank" rel="noopener noreferrer" className="text-primary underline [overflow-wrap:anywhere]">
                  {website}
                </a>
              ) : (
                <span className="[overflow-wrap:anywhere]">{website}</span>
              )}
            </p>
          )}
        </Section>
      )}
      {place.careers && (
        <Section title="Carreras">
          <List items={place.careers} />
        </Section>
      )}
      {place.services && (
        <Section title="Servicios">
          <List items={place.services} />
        </Section>
      )}
      </div>
    </aside>
  )
}
