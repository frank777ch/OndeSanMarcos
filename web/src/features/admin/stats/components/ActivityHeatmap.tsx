import { useState } from 'react'
import { cn } from '@/lib/cn'
import { cellColor } from '../chart'
import { WEEKDAYS, formatInt } from '../format'
import type { StatsActivity } from '../types'

type Metric = 'visits' | 'queries'
const METRICS: { key: Metric; label: string }[] = [
  { key: 'visits', label: 'Visitas' },
  { key: 'queries', label: 'Consultas' },
]

/** Actividad por día de la semana y hora de Lima (RF-41.26). */
export function ActivityHeatmap({ activity }: { activity: StatsActivity }) {
  const [metric, setMetric] = useState<Metric>('visits')
  const grid = metric === 'visits' ? activity.heatmapVisits : activity.heatmapQueries
  const max = Math.max(0, ...grid.flat())
  const label = METRICS.find((m) => m.key === metric)!.label.toLowerCase()

  return (
    <div className="flex flex-col gap-3">
      <div role="group" aria-label="Medida" className="inline-flex self-start rounded-md border border-border bg-surface p-1">
        {METRICS.map((m) => (
          <button
            key={m.key}
            type="button"
            aria-pressed={metric === m.key}
            onClick={() => setMetric(m.key)}
            className={cn(
              'rounded-sm border-0 px-3 py-1.5 text-sm font-medium',
              metric === m.key ? 'bg-bg text-ink shadow-sm' : 'bg-transparent text-muted hover:text-ink',
            )}
          >
            {m.label}
          </button>
        ))}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[36rem] border-separate border-spacing-0.5 text-xs">
          <caption className="sr-only">{`${METRICS.find((m) => m.key === metric)!.label} por día de la semana y hora`}</caption>
          <thead>
            <tr>
              <th scope="col" className="w-20" />
              {Array.from({ length: 24 }, (_, h) => (
                <th key={h} scope="col" className="font-normal text-muted">
                  {h % 3 === 0 ? h : <span className="sr-only">{h}</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid.map((row, d) => (
              <tr key={WEEKDAYS[d]}>
                <th scope="row" className="pr-2 text-left font-normal text-muted">
                  {WEEKDAYS[d].slice(0, 3)}
                  <span className="sr-only">{WEEKDAYS[d].slice(3)}</span>
                </th>
                {row.map((value, h) => (
                  <td
                    key={h}
                    title={`${WEEKDAYS[d]}, ${h}:00–${h + 1}:00 · ${formatInt(value)} ${label}`}
                    className="h-6 rounded-sm"
                    style={{ background: cellColor(value, max) }}
                  >
                    <span className="sr-only">{formatInt(value)}</span>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center gap-2 text-xs text-muted" aria-hidden="true">
        <span>Menos</span>
        <span
          className="inline-block h-2 w-24 rounded-full"
          style={{ background: 'linear-gradient(to right, var(--color-surface), var(--color-series-1))' }}
        />
        <span>Más ({formatInt(max)})</span>
      </div>
    </div>
  )
}
