import { formatDateTime, formatInt, OUTCOME_LABELS } from '../format'
import type { Gap } from '../types'

/**
 * Preguntas sin respuesta o búsquedas sin resultado más frecuentes (RF-41.28). Una pregunta de
 * seguimiento muestra debajo cómo la entendió el asistente (RF-42.15).
 */
export function GapsTable({ gaps, caption, queryLabel }: { gaps: Gap[]; caption: string; queryLabel: string }) {
  const withOutcome = gaps.some((g) => g.outcome)
  return (
    <div className="max-h-96 overflow-y-auto">
      <table className="w-full border-collapse text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="sticky top-0 bg-bg">
          <tr className="text-left text-muted">
            <th scope="col" className="py-2 font-medium">{queryLabel}</th>
            <th scope="col" className="py-2 text-right font-medium">Veces</th>
            {withOutcome && <th scope="col" className="py-2 pl-4 font-medium">Resultado</th>}
            <th scope="col" className="py-2 pl-4 font-medium">Última vez</th>
          </tr>
        </thead>
        <tbody>
          {gaps.map((g) => (
            <tr key={`${g.query}-${g.outcome ?? ''}-${g.understood ?? ''}`} className="border-t border-border align-top">
              <td className="py-2 pr-2 break-words">
                {g.query}
                {g.understood && <span className="mt-0.5 block text-xs text-muted">Entendida como: {g.understood}</span>}
              </td>
              <td className="py-2 text-right tabular-nums">{formatInt(g.count)}</td>
              {withOutcome && <td className="py-2 pl-4 whitespace-nowrap">{g.outcome ? (OUTCOME_LABELS[g.outcome] ?? g.outcome) : '—'}</td>}
              <td className="py-2 pl-4 whitespace-nowrap text-muted">{formatDateTime(g.lastAt)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
