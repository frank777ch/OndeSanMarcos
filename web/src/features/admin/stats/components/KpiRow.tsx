import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'
import { cn } from '@/lib/cn'
import { describeChange } from '../chart'
import { formatInt, formatPct } from '../format'
import type { Kpi, StatsSummary } from '../types'

interface TileSpec {
  key: Exclude<keyof StatsSummary, 'unanswered'>
  label: string
  pct?: boolean
  /** `true` si bajar es mejor (los porcentajes de fallos). */
  lowerIsBetter?: boolean
}

const TILES: TileSpec[] = [
  { key: 'visits', label: 'Visitas' },
  { key: 'queries', label: 'Consultas al asistente' },
  { key: 'unansweredPct', label: 'Sin respuesta', pct: true, lowerIsBetter: true },
  { key: 'routes', label: 'Rutas calculadas' },
  { key: 'placeViews', label: 'Fichas abiertas' },
  { key: 'emptySearchPct', label: 'Búsquedas sin resultado', pct: true, lowerIsBetter: true },
]

function Tile({ spec, kpi, detail }: { spec: TileSpec; kpi: Kpi; detail?: string }) {
  const change = describeChange(kpi, spec.pct)
  const better = change && change.direction !== 'flat' && (change.direction === 'down') === Boolean(spec.lowerIsBetter)
  const Icon = !change || change.direction === 'flat' ? Minus : change.direction === 'up' ? ArrowUpRight : ArrowDownRight
  return (
    <div className="flex flex-col gap-1 rounded-lg border border-border bg-bg p-4">
      <dt className="text-sm text-muted">{spec.label}</dt>
      <dd className="m-0 font-display text-3xl leading-tight">{spec.pct ? formatPct(kpi.value) : formatInt(kpi.value)}</dd>
      <dd className="m-0 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-sm">
        {change ? (
          <span
            data-trend={change.direction === 'flat' ? 'flat' : better ? 'better' : 'worse'}
            className={cn(
              'inline-flex items-center gap-1 font-medium whitespace-nowrap',
              change.direction === 'flat' ? 'text-muted' : better ? 'text-success' : 'text-danger',
            )}
          >
            <Icon size={16} aria-hidden="true" className="shrink-0" />
            {change.text}
            <span className="sr-only">{change.direction === 'flat' ? '' : better ? ' (mejor)' : ' (peor)'}</span>
          </span>
        ) : (
          <span className="whitespace-nowrap text-muted">sin datos previos</span>
        )}
        <span className="whitespace-nowrap text-muted">vs. periodo anterior</span>
      </dd>
      {detail && <dd className="m-0 text-xs text-muted">{detail}</dd>}
    </div>
  )
}

/** Fila de KPIs del periodo (RF-41.24). */
export function KpiRow({ summary }: { summary: StatsSummary }) {
  const u = summary.unanswered
  const unansweredDetail = `Sin información ${formatInt(u.noInfo)} · Fuera de tema ${formatInt(u.outOfScope)} · Error ${formatInt(u.error)}`
  return (
    // Columnas fijas por ancho de ventana (no del contenido): al abrir o cerrar la barra lateral
    // las tarjetas se estiran sin saltar de fila.
    <dl className="m-0 grid grid-cols-3 gap-4 2xl:grid-cols-6">
      {TILES.map((spec) => (
        <Tile key={spec.key} spec={spec} kpi={summary[spec.key]} detail={spec.key === 'unansweredPct' ? unansweredDetail : undefined} />
      ))}
    </dl>
  )
}
