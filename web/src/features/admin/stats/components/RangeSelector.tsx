import { cn } from '@/lib/cn'
import { RANGE_OPTIONS, type RangeDays } from '../types'

/** Periodo del panel: 7, 30 o 90 días (RF-41.23). */
export function RangeSelector({ value, onChange }: { value: RangeDays; onChange: (days: RangeDays) => void }) {
  return (
    <div role="group" aria-label="Periodo" className="inline-flex rounded-md border border-border bg-surface p-1">
      {RANGE_OPTIONS.map((days) => (
        <button
          key={days}
          type="button"
          aria-pressed={value === days}
          onClick={() => onChange(days)}
          className={cn(
            'rounded-sm border-0 px-4 py-2 text-sm font-medium',
            value === days ? 'bg-bg text-ink shadow-sm' : 'bg-transparent text-muted hover:text-ink',
          )}
        >
          {days} días
        </button>
      ))}
    </div>
  )
}
