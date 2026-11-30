import { useId, type ReactNode } from 'react'
import { Button } from '@/components/Button/Button'
import { cn } from '@/lib/cn'
import type { BlockState } from '../types'

interface StatsBlockProps<T> {
  title: string
  description?: string
  state: BlockState<T>
  /** Si devuelve `true`, se muestra «Sin datos en este periodo» en lugar del contenido. */
  isEmpty?: (data: T) => boolean
  onRetry: () => void
  children: (data: T) => ReactNode
  className?: string
}

/** Tarjeta de un bloque del panel con sus estados de carga, error y vacío (RF-41.29). */
export function StatsBlock<T>({ title, description, state, isEmpty, onRetry, children, className }: StatsBlockProps<T>) {
  const titleId = useId()
  return (
    <section aria-labelledby={titleId} className={cn('flex min-w-0 flex-col gap-4 rounded-lg border border-border bg-bg p-6', className)}>
      <header>
        <h2 id={titleId} className="text-lg">
          {title}
        </h2>
        {description && <p className="m-0 text-sm text-muted">{description}</p>}
      </header>
      {state.status === 'loading' ? (
        <p role="status" className="m-0 text-muted">
          Cargando…
        </p>
      ) : state.status === 'error' ? (
        <div role="alert" className="flex flex-col items-start gap-3">
          <p className="m-0">No pudimos cargar este bloque.</p>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            Reintentar
          </Button>
        </div>
      ) : isEmpty?.(state.data) ? (
        <p className="m-0 text-muted">Sin datos en este periodo.</p>
      ) : (
        children(state.data)
      )}
    </section>
  )
}
