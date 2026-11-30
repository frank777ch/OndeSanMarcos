import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { ActivityHeatmap } from '@/features/admin/stats/components/ActivityHeatmap'
import { DailyChart } from '@/features/admin/stats/components/DailyChart'
import { GapsTable } from '@/features/admin/stats/components/GapsTable'
import { KpiRow } from '@/features/admin/stats/components/KpiRow'
import { RangeSelector } from '@/features/admin/stats/components/RangeSelector'
import { RankingBars, type RankingItem } from '@/features/admin/stats/components/RankingBars'
import { StatsBlock } from '@/features/admin/stats/components/StatsBlock'
import { breakdown } from '@/features/admin/stats/format'
import { useStatsStore } from '@/features/admin/stats/store/useStatsStore'
import type { PlaceCount, StatsActivity } from '@/features/admin/stats/types'
import { useAdminPlacesStore } from '@/features/admin/places/store/useAdminPlacesStore'

const toItems = (list: PlaceCount[], withKind = false): RankingItem[] =>
  list.map((p) => ({
    id: p.placeId,
    label: p.name,
    count: p.count,
    detail: [breakdown(p.byOrigin), withKind ? breakdown(p.byOriginKind) : ''].filter(Boolean).join(' — ') || undefined,
  }))

const noActivity = (a: StatsActivity) => a.daily.every((d) => d.visits + d.queries + d.routes === 0)

/** Pestaña «Estadísticas»: cómo se usa la web y qué no sabe responder el asistente (HU-41). */
export function AdminStatsPage() {
  const days = useStatsStore((s) => s.days)
  const blocks = useStatsStore((s) => s.blocks)
  const { setDays, load } = useStatsStore.getState()
  const navigate = useNavigate()

  useEffect(() => {
    useStatsStore.getState().load()
  }, [])

  const editPlace = (placeId: number) => {
    useAdminPlacesStore.getState().requestEdit(placeId)
    navigate('/admin/lugares')
  }
  const editLabel = (item: RankingItem) => `Editar ${item.label}`

  return (
    // `relative`: los textos `sr-only` (position: absolute) quedan dentro de esta zona de scroll; sin él
    // se ubican respecto al `main` del layout y lo estiran hasta el largo de todo el panel.
    <section aria-label="Estadísticas" className="relative h-full overflow-y-auto p-8">
      <div className="flex flex-col gap-6">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl">Estadísticas</h1>
            <p className="m-0 text-sm text-muted">Uso anónimo de la web. Horas y días en hora de Lima.</p>
          </div>
          <RangeSelector value={days} onChange={setDays} />
        </header>

        <StatsBlock title="Resumen" state={blocks.summary} onRetry={load}>
          {(summary) => <KpiRow summary={summary} />}
        </StatsBlock>

        <StatsBlock title="Actividad por día" state={blocks.activity} isEmpty={noActivity} onRetry={load}>
          {(activity) => <DailyChart daily={activity.daily} />}
        </StatsBlock>

        <StatsBlock
          title="Actividad por día y hora"
          description="Cuándo se usa más la web."
          state={blocks.activity}
          isEmpty={noActivity}
          onRetry={load}
        >
          {(activity) => <ActivityHeatmap activity={activity} />}
        </StatsBlock>

        <div className="grid gap-6 lg:grid-cols-2">
          <StatsBlock
            title="Lugares más vistos"
            description="Fichas abiertas, por origen."
            state={blocks.rankings}
            isEmpty={(r) => r.placesViewed.length === 0}
            onRetry={load}
          >
            {(r) => <RankingBars items={toItems(r.placesViewed)} onSelect={editPlace} selectLabel={editLabel} />}
          </StatsBlock>
          <StatsBlock
            title="Destinos de ruta"
            description="Rutas de la web y del asistente."
            state={blocks.rankings}
            isEmpty={(r) => r.routeDestinations.length === 0}
            onRetry={load}
          >
            {(r) => <RankingBars items={toItems(r.routeDestinations, true)} onSelect={editPlace} selectLabel={editLabel} />}
          </StatsBlock>
          <StatsBlock
            title="Lugares que menciona el asistente"
            state={blocks.rankings}
            isEmpty={(r) => r.assistantPlaces.length === 0 && r.neverMentioned.length === 0}
            onRetry={load}
          >
            {(r) => (
              <div className="flex flex-col gap-6">
                {r.assistantPlaces.length > 0 ? (
                  <RankingBars items={toItems(r.assistantPlaces)} onSelect={editPlace} selectLabel={editLabel} />
                ) : (
                  <p className="m-0 text-muted">El asistente no mencionó lugares en este periodo.</p>
                )}
                {r.neverMentioned.length > 0 && (
                  <div>
                    <h3 className="mb-2 text-base">Nunca mencionados ({r.neverMentioned.length})</h3>
                    <p className="mt-0 mb-2 text-sm text-muted">Puede que les falte información en el asistente.</p>
                    <ul className="m-0 flex max-h-48 list-none flex-wrap gap-2 overflow-y-auto p-0">
                      {r.neverMentioned.map((p) => (
                        <li key={p.placeId}>
                          <button
                            type="button"
                            onClick={() => editPlace(p.placeId)}
                            aria-label={`Editar ${p.name}`}
                            className="rounded-full border border-border bg-surface px-3 py-1 text-sm text-ink hover:bg-surface-strong"
                          >
                            {p.name}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </StatsBlock>
          <StatsBlock
            title="Eventos más vistos"
            description="Vistos en la ficha de su lugar."
            state={blocks.rankings}
            isEmpty={(r) => r.eventsViewed.length === 0}
            onRetry={load}
          >
            {(r) => <RankingBars items={r.eventsViewed.map((e) => ({ id: e.eventId, label: e.title, count: e.count }))} />}
          </StatsBlock>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <StatsBlock
            title="Preguntas sin respuesta"
            description="Lo que el asistente no supo responder: candidatas a sumar al corpus."
            state={blocks.gaps}
            isEmpty={(g) => g.unanswered.length === 0}
            onRetry={load}
          >
            {(g) => <GapsTable gaps={g.unanswered} caption="Preguntas sin respuesta" queryLabel="Pregunta" />}
          </StatsBlock>
          <StatsBlock
            title="Búsquedas sin resultado"
            description="Lo que se buscó en el mapa y no se encontró."
            state={blocks.gaps}
            isEmpty={(g) => g.emptySearches.length === 0}
            onRetry={load}
          >
            {(g) => <GapsTable gaps={g.emptySearches} caption="Búsquedas sin resultado" queryLabel="Búsqueda" />}
          </StatsBlock>
        </div>
      </div>
    </section>
  )
}
