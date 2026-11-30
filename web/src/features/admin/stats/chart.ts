/** Cálculos de los gráficos del panel de estadísticas (HU-41), aparte de los componentes. */
import type { Kpi } from './types'

type SeriesKey = 'visits' | 'queries' | 'routes'

export const SERIES: { key: SeriesKey; label: string; color: string }[] = [
  { key: 'visits', label: 'Visitas', color: 'var(--color-series-1)' },
  { key: 'queries', label: 'Consultas', color: 'var(--color-series-2)' },
  { key: 'routes', label: 'Rutas', color: 'var(--color-series-3)' },
]

/** Máximo «redondo» del eje y cuatro divisiones: 0, 25, 50, 75, 100… */
export function niceScale(max: number): { top: number; step: number } {
  if (max <= 0) return { top: 4, step: 1 }
  const raw = max / 4
  const pow = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * pow).find((s) => s >= raw) ?? raw
  return { top: Math.ceil(max / step) * step, step }
}

/** Variación frente al periodo anterior: % para conteos, puntos para porcentajes. */
export function describeChange(kpi: Kpi, pct = false): { text: string; direction: 'up' | 'down' | 'flat' } | null {
  const diff = kpi.value - kpi.previous
  const direction = diff > 0 ? 'up' : diff < 0 ? 'down' : 'flat'
  if (pct) {
    const pts = Math.round(Math.abs(diff) * 10) / 10
    return { text: direction === 'flat' ? 'igual' : `${diff > 0 ? '+' : '−'}${pts.toLocaleString('es-PE')} pts`, direction }
  }
  if (kpi.previous === 0) return kpi.value === 0 ? { text: 'igual', direction: 'flat' } : null
  const rel = Math.round((Math.abs(diff) / kpi.previous) * 100)
  return { text: direction === 'flat' ? 'igual' : `${diff > 0 ? '+' : '−'}${rel} %`, direction }
}

/** Intensidad de una celda: un solo tono, del fondo (0) al color pleno (máximo). */
export function cellColor(value: number, max: number): string {
  if (value <= 0 || max <= 0) return 'var(--color-surface)'
  const pct = Math.round(15 + (value / max) * 85)
  return `color-mix(in oklab, var(--color-series-1) ${pct}%, var(--color-surface))`
}
