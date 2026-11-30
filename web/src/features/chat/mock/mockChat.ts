import { usePlacesStore } from '@/features/map/store/usePlacesStore'
import { normalizeText } from '@/features/map/utils/search'
import type { ChatResponse, LocationResult } from '../types'

/** Latencia simulada para que se vea el indicador «escribiendo…». */
export const MOCK_DELAY_MS = 700

/** Texto en minúsculas, sin tildes y con las palabras separadas por un espacio. */
function words(text: string): string {
  return normalizeText(text).replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
}

/** Respuesta de demostración: busca por nombre o palabra clave (palabras completas). */
export function buildMockResponse(query: string): ChatResponse {
  const haystack = ` ${words(query)} `
  const matches = usePlacesStore.getState().places.filter((place) =>
    [place.name, ...place.keywords].some((term) => {
      const t = words(term)
      return t !== '' && haystack.includes(` ${t} `)
    }),
  )

  if (matches.length === 0) {
    return {
      answer:
        'No encontré un lugar para tu consulta. Prueba mencionando sitios como la Biblioteca Central ' +
        'o una facultad. (Respuesta de demostración: el asistente no está conectado al backend.)',
      locations: [],
      drawRoute: false,
      destination: null,
      route: null,
    }
  }

  const locations: LocationResult[] = matches.map((place) => ({
    id: place.slug,
    name: place.name,
    schedule: place.schedule,
  }))
  const answer =
    matches.length === 1
      ? `Claro, te ubico ${matches[0].name}. Toca "Ver en el mapa" para verlo.`
      : `Encontré ${matches.length} lugares relacionados con tu consulta. Toca "Ver en el mapa" en cualquiera para verlo.`

  return { answer, locations, drawRoute: false, destination: null, route: null }
}

/** Pausa entre palabras de la respuesta simulada, para que también se vea escribirse (HU-43). */
export const MOCK_WORD_MS = 40

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/** Respuesta simulada: tras `MOCK_DELAY_MS` entrega el texto palabra a palabra y luego la completa. */
export async function mockChatQuery(query: string, onDelta: (text: string) => void = () => {}): Promise<ChatResponse> {
  await wait(MOCK_DELAY_MS)
  const response = buildMockResponse(query)
  const words = response.answer.split(/(?<= )/)
  for (const [i, word] of words.entries()) {
    if (i > 0) await wait(MOCK_WORD_MS)
    onDelta(word)
  }
  return response
}
