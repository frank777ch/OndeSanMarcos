/** Formatos del panel de estadísticas (es-PE). */
const integer = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 0 })
const decimal = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 1 })
const shortDay = new Intl.DateTimeFormat('es-PE', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const longDay = new Intl.DateTimeFormat('es-PE', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
const dateTime = new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Lima' })

export const formatInt = (n: number) => integer.format(n)
export const formatPct = (n: number) => `${decimal.format(n)} %`
/** `2026-11-02` → «2 nov.» (la fecha ya es un día de Lima: se formatea sin mover la zona). */
export const formatShortDay = (iso: string) => shortDay.format(new Date(`${iso}T00:00:00Z`))
export const formatLongDay = (iso: string) => longDay.format(new Date(`${iso}T00:00:00Z`))
export const formatDateTime = (d: Date) => (Number.isNaN(d.getTime()) ? '—' : dateTime.format(d))

export const WEEKDAYS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']

export const ORIGIN_LABELS: Record<string, string> = {
  map: 'Mapa',
  search: 'Búsqueda',
  chat: 'Asistente',
  other: 'Otro',
  planner: 'Planificador',
  place_card: 'Ficha',
  my_location: 'Desde mi ubicación',
  place: 'Desde un lugar',
}

export const OUTCOME_LABELS: Record<string, string> = {
  no_info: 'Sin información',
  out_of_scope: 'Fuera de tema',
  error: 'Error',
}

/** «Mapa 10 · Búsqueda 3», del mayor al menor. */
export function breakdown(counts: Record<string, number>): string {
  return Object.entries(counts)
    .sort((a, b) => b[1] - a[1])
    .map(([k, n]) => `${ORIGIN_LABELS[k] ?? k} ${formatInt(n)}`)
    .join(' · ')
}
