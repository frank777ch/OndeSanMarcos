import { useState, type PointerEvent } from 'react'
import { Button } from '@/components/Button/Button'
import { niceScale, SERIES } from '../chart'
import { formatInt, formatLongDay, formatShortDay } from '../format'
import type { DailyPoint } from '../types'
import { useElementWidth } from './useElementWidth'

const HEIGHT = 240
const M = { top: 12, right: 16, bottom: 28, left: 44 }

/** Visitas, consultas y rutas por día (RF-41.25), con tooltip al pasar el cursor y vista de tabla. */
export function DailyChart({ daily }: { daily: DailyPoint[] }) {
  const [wrapRef, width] = useElementWidth<HTMLDivElement>(720)
  const [hover, setHover] = useState<number | null>(null)
  const [asTable, setAsTable] = useState(false)

  const plotW = Math.max(1, width - M.left - M.right)
  const plotH = HEIGHT - M.top - M.bottom
  const max = Math.max(0, ...daily.flatMap((d) => SERIES.map((s) => d[s.key])))
  const { top, step } = niceScale(max)
  const n = daily.length
  const x = (i: number) => M.left + (n <= 1 ? plotW / 2 : (i * plotW) / (n - 1))
  const y = (v: number) => M.top + plotH - (v / top) * plotH
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step)
  const labelEvery = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(plotW / 72))))

  const onMove = (e: PointerEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const i = n <= 1 ? 0 : Math.round(((e.clientX - box.left) / box.width) * (n - 1))
    setHover(Math.min(n - 1, Math.max(0, i)))
  }

  const point = hover !== null ? daily[hover] : null

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <ul aria-label="Leyenda" className="m-0 flex list-none flex-wrap gap-4 p-0 text-sm">
          {SERIES.map((s) => (
            <li key={s.key} className="flex items-center gap-2">
              <span aria-hidden="true" className="inline-block h-0.5 w-4 rounded-full" style={{ background: s.color }} />
              {s.label}
            </li>
          ))}
        </ul>
        <Button size="sm" variant="secondary" aria-pressed={asTable} onClick={() => setAsTable((v) => !v)}>
          {asTable ? 'Ver gráfico' : 'Ver tabla'}
        </Button>
      </div>

      {asTable ? (
        <div className="max-h-80 overflow-y-auto">
          <table className="w-full border-collapse text-sm">
            <caption className="sr-only">Actividad diaria</caption>
            <thead>
              <tr className="text-left text-muted">
                <th scope="col" className="py-2 font-medium">Día</th>
                {SERIES.map((s) => (
                  <th key={s.key} scope="col" className="py-2 text-right font-medium">{s.label}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {daily.map((d) => (
                <tr key={d.date} className="border-t border-border">
                  <th scope="row" className="py-1.5 text-left font-normal">{formatLongDay(d.date)}</th>
                  {SERIES.map((s) => (
                    <td key={s.key} className="py-1.5 text-right tabular-nums">{formatInt(d[s.key])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div ref={wrapRef} className="relative">
          {/* El SVG siempre llena el contenedor y escala su dibujo (viewBox) mientras el ancho medido se
              pone al día: al animar la barra lateral no queda un hueco que luego «salta». */}
          <svg
            width="100%"
            height={HEIGHT}
            viewBox={`0 0 ${width} ${HEIGHT}`}
            preserveAspectRatio="none"
            role="img"
            aria-label="Gráfico de visitas, consultas y rutas por día"
            className="block"
          >
            {ticks.map((t) => (
              <g key={t}>
                <line x1={M.left} x2={M.left + plotW} y1={y(t)} y2={y(t)} stroke="var(--color-border)" strokeWidth={1} />
                <text x={M.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize={11} fill="var(--color-muted)">
                  {formatInt(t)}
                </text>
              </g>
            ))}
            {daily.map((d, i) =>
              i % labelEvery === 0 ? (
                <text key={d.date} x={x(i)} y={HEIGHT - 8} textAnchor="middle" fontSize={11} fill="var(--color-muted)">
                  {formatShortDay(d.date)}
                </text>
              ) : null,
            )}
            {hover !== null && (
              <line x1={x(hover)} x2={x(hover)} y1={M.top} y2={M.top + plotH} stroke="var(--color-border-strong)" strokeWidth={1} />
            )}
            {SERIES.map((s) => (
              <path
                key={s.key}
                data-series={s.key}
                d={daily.map((d, i) => `${i === 0 ? 'M' : 'L'}${x(i)},${y(d[s.key])}`).join(' ')}
                fill="none"
                stroke={s.color}
                strokeWidth={2}
                strokeLinejoin="round"
                strokeLinecap="round"
                vectorEffect="non-scaling-stroke"
              />
            ))}
            {point &&
              SERIES.map((s) => (
                <circle key={s.key} cx={x(hover!)} cy={y(point[s.key])} r={4} fill={s.color} stroke="var(--color-bg)" strokeWidth={2} />
              ))}
            <rect
              x={M.left}
              y={M.top}
              width={plotW}
              height={plotH}
              fill="transparent"
              onPointerMove={onMove}
              onPointerLeave={() => setHover(null)}
            />
          </svg>
          {point && (
            <div
              role="tooltip"
              className="pointer-events-none absolute top-2 z-10 min-w-40 rounded-md border border-border bg-bg p-3 text-sm shadow-lg"
              style={x(hover!) > width / 2 ? { right: width - x(hover!) + 12 } : { left: x(hover!) + 12 }}
            >
              <p className="m-0 mb-1 font-medium">{formatLongDay(point.date)}</p>
              {SERIES.map((s) => (
                <p key={s.key} className="m-0 flex items-center justify-between gap-4">
                  <span className="flex items-center gap-2">
                    <span aria-hidden="true" className="inline-block size-2 rounded-full" style={{ background: s.color }} />
                    {s.label}
                  </span>
                  <span className="tabular-nums">{formatInt(point[s.key])}</span>
                </p>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
