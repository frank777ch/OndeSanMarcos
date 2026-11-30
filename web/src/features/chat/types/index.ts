/** Lugar del campus que el asistente nombra en una respuesta. */
export interface LocationResult {
  id: string
  name: string
  schedule?: string
}

export interface Coordinate {
  latitude: number
  longitude: number
}

/** Mensaje anterior de la conversación abierta, que se envía con cada pregunta (HU-42). */
export interface ChatTurn {
  role: 'user' | 'assistant'
  text: string
}

/** Ruta que pide la pregunta (HU-46): ids de lugar como `LocationResult.id` (slugs). */
export interface ChatRoute {
  /** Lugar de partida, si la pregunta lo nombra («desde la biblioteca…»). */
  originId: string | null
  destinationId: string
}

/** Respuesta del asistente, ya normalizada a camelCase. */
export interface ChatResponse {
  answer: string
  locations: LocationResult[]
  /** El backend pide trazar una ruta hacia `destination` (HU-13/14). */
  drawRoute: boolean
  destination: Coordinate | null
  /** Origen y destino para abrir el planificador desde la tarjeta (HU-46). */
  route: ChatRoute | null
}
