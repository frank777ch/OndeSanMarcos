import { Config } from '@/config'
import { mockChatQuery } from '@/features/chat/mock/mockChat'
import type { ChatResponse, ChatTurn, Coordinate } from '@/features/chat/types'
import { ApiError, apiClient } from './client'

/** Forma cruda del backend (snake_case). */
interface ChatApiResponse {
  answer?: unknown
  locations?: { id: string; name: string; schedule?: string | null }[] | null
  draw_route?: boolean | null
  destination?: Coordinate | null
  route?: { origin?: string | null; destination?: string | null } | null
}

/** Evento del flujo de `POST /api/chat/stream` (HU-43), una línea JSON cada uno. */
type StreamEvent =
  | { type: 'delta'; text: string }
  | { type: 'done'; response: ChatApiResponse }
  | { type: 'error'; message: string }

const ENDPOINT = '/api/chat/stream'

/**
 * La respuesta se cortó a mitad: el servidor avisó de un error o cerró el flujo sin terminar
 * (RF-43.10). El texto recibido hasta entonces ya se entregó con `onDelta`.
 */
export class StreamCutError extends Error {
  constructor(detail: string) {
    super('La respuesta se cortó. Inténtalo de nuevo.')
    this.name = 'StreamCutError'
    this.cause = detail
  }
}

function toChatResponse(raw: ChatApiResponse | null | undefined): ChatResponse {
  if (typeof raw?.answer !== 'string') {
    throw new ApiError('invalid', `POST ${ENDPOINT}: la respuesta no trae "answer" como texto`)
  }
  return {
    answer: raw.answer,
    locations: (raw.locations ?? []).map((l) => ({
      id: l.id,
      name: l.name,
      schedule: l.schedule ?? undefined,
    })),
    drawRoute: raw.draw_route ?? false,
    destination: raw.destination ?? null,
    route: raw.route?.destination
      ? { originId: raw.route.origin ?? null, destinationId: raw.route.destination }
      : null,
  }
}

/**
 * Envía una consulta al asistente y entrega el texto a medida que se redacta (HU-43):
 * `POST /api/chat/stream` con `{ query, history? }`.
 *
 * `onDelta` recibe cada trozo de texto; la promesa se resuelve con la respuesta completa, cuyo
 * `answer` es el texto final (puede diferir en espacios de la suma de trozos: manda el final).
 * `history` son los últimos mensajes de la conversación abierta (HU-42); vacío no se envía.
 * Con el mock activo no hay red: la respuesta simulada también llega por partes.
 */
export async function sendChatQuery(
  query: string,
  history: ChatTurn[] = [],
  onDelta: (text: string) => void = () => {},
): Promise<ChatResponse> {
  if (Config.api.useMockChat) return mockChatQuery(query, onDelta)

  const body = history.length > 0 ? { query, history } : { query }
  let response: ChatResponse | undefined
  await apiClient.postStream(ENDPOINT, body, (value) => {
    const event = value as StreamEvent
    if (event?.type === 'delta' && typeof event.text === 'string') onDelta(event.text)
    else if (event?.type === 'done') response = toChatResponse(event.response)
    else if (event?.type === 'error') throw new StreamCutError(String(event.message))
  })
  if (!response) throw new StreamCutError(`POST ${ENDPOINT}: el flujo terminó sin "done"`)
  return response
}
