import { formatInt } from '../format'

export interface RankingItem {
  id: number
  label: string
  count: number
  /** Desglose para el texto de ayuda, p. ej. «Mapa 10 · Búsqueda 3». */
  detail?: string
}

interface RankingBarsProps {
  items: RankingItem[]
  /** Si se da, cada nombre es un botón (p. ej. para abrir la edición del lugar, RF-41.27). */
  onSelect?: (id: number) => void
  selectLabel?: (item: RankingItem) => string
}

/** Barras horizontales con el número a la vista (RF-41.27). */
export function RankingBars({ items, onSelect, selectLabel }: RankingBarsProps) {
  const max = Math.max(1, ...items.map((i) => i.count))
  return (
    <ol className="m-0 flex list-none flex-col gap-3 p-0">
      {items.map((item) => (
        <li key={item.id} className="flex flex-col gap-1" title={item.detail}>
          <div className="flex items-baseline justify-between gap-3 text-sm">
            {onSelect ? (
              <button
                type="button"
                onClick={() => onSelect(item.id)}
                aria-label={selectLabel?.(item)}
                className="min-w-0 truncate border-0 bg-transparent p-0 text-left text-ink underline-offset-2 hover:underline"
              >
                {item.label}
              </button>
            ) : (
              <span className="min-w-0 truncate">{item.label}</span>
            )}
            <span className="shrink-0 font-medium tabular-nums">{formatInt(item.count)}</span>
          </div>
          <div className="h-2 rounded-full bg-surface">
            <div
              className="h-2 rounded-full"
              style={{ width: `${(item.count / max) * 100}%`, background: 'var(--color-series-1)' }}
            />
          </div>
          {item.detail && <p className="m-0 text-xs text-muted">{item.detail}</p>}
        </li>
      ))}
    </ol>
  )
}
