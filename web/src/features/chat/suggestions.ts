/**
 * Preguntas sugeridas del chat vacío (HU-06, RF-06.5). Cortas (hasta 30 caracteres, para caber en
 * una columna de móvil) y probadas con el asistente: todas nombran un lugar de la semilla o, como
 * «¿Dónde puedo almorzar?», se admiten por búsqueda (HU-45). Si se despublica uno de esos lugares,
 * hay que revisar la lista.
 */
export const SUGGESTIONS: readonly string[] = [
  '¿Dónde está el comedor?',
  'Horario de la biblioteca',
  '¿Cómo llego a la Clínica?',
  '¿Dónde puedo almorzar?',
  '¿Dónde queda el estadio?',
  '¿Cómo llego al gimnasio?',
  '¿Dónde está Derecho?',
  '¿Dónde queda Sistemas?',
  'Horario del gimnasio',
]

/** Cuántas sugerencias se muestran a la vez. */
export const SUGGESTION_COUNT = 3

/** `count` preguntas distintas de `list`, al azar (Fisher-Yates parcial). */
export function pickSuggestions(
  list: readonly string[] = SUGGESTIONS,
  count = SUGGESTION_COUNT,
  random: () => number = Math.random,
): string[] {
  const pool = [...list]
  const n = Math.min(count, pool.length)
  for (let i = 0; i < n; i++) {
    const j = i + Math.floor(random() * (pool.length - i))
    ;[pool[i], pool[j]] = [pool[j], pool[i]]
  }
  return pool.slice(0, n)
}
