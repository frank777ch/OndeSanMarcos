import { create } from 'zustand'
import { ApiError } from '@/services/api/client'
import { sendChatQuery, StreamCutError } from '@/services/api/chatApi'
import type { ChatRoute, ChatTurn, LocationResult } from '../types'
import { normalizeQuery } from '../utils/query'

export type ChatMessage =
  | { id: string; role: 'user'; text: string }
  | {
      id: string
      role: 'assistant'
      text: string
      places: LocationResult[]
      /** Ruta que pidió la pregunta: la tarjeta del destino ofrece «Cómo llegar» (HU-46). */
      route?: ChatRoute | null
      /**
       * `streaming`: se está escribiendo; `incomplete`: se cortó a mitad (HU-43). Sin valor, la
       * respuesta está completa.
       */
      state?: 'streaming' | 'incomplete'
    }

export type ChatStatus = 'idle' | 'sending' | 'error'

interface ChatState {
  messages: ChatMessage[]
  status: ChatStatus
  /** Mensaje legible del último fallo; solo tiene valor con `status === 'error'`. */
  error: string | null
  /** Última pregunta enviada, para «Reintentar». */
  lastQuery: string | null
  /** Conversación que acompañó a `lastQuery`: el reintento la reenvía igual (RF-42.2). */
  lastHistory: ChatTurn[]
  /** Envía la pregunta. No hace nada si está vacía o ya hay una consulta en curso. */
  send: (text: string) => Promise<void>
  /** Repite la última pregunta tras un error, sin duplicar el mensaje del usuario. */
  retry: () => Promise<void>
}

const GENERIC_ERROR = 'El asistente tuvo un problema. Inténtalo de nuevo.'

/** Mensajes anteriores que se envían con cada pregunta: 3 preguntas y sus respuestas (RF-42.1). */
export const HISTORY_SIZE = 6

/**
 * Los últimos mensajes de la conversación, sin la pregunta nueva. Los errores no son mensajes
 * (viven en `status` y `error`), así que nunca se envían (RF-42.2).
 */
const historyOf = (messages: ChatMessage[]): ChatTurn[] =>
  messages
    // Una respuesta a medias no es parte de la conversación (RF-43.11).
    .filter((m) => m.role === 'user' || !m.state)
    .slice(-HISTORY_SIZE)
    .map(({ role, text }) => ({ role, text }))

const CUT_ERROR = 'La respuesta se cortó. Inténtalo de nuevo.'

/**
 * Ritmo al que se muestra el texto que llega (RF-43.16). Gemini manda trozos grandes y muy
 * seguidos: mostrarlos tal cual hace que la respuesta aparezca de golpe. El texto se guarda y se
 * muestra a `charsPerSecond`, acelerando si se acumula tanto que iría más de `maxLagMs` por detrás
 * de lo recibido. `charsPerSecond: 0` lo muestra al instante (también con «reducir movimiento»).
 */
export const reveal = { charsPerSecond: 70, maxLagMs: 1500 }
const REVEAL_TICK_MS = 30

const reducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches === true

/** Cuántos caracteres mostrar en este paso, sin partir un emoji (par sustituto). */
function nextSlice(backlog: string): number {
  const steady = Math.ceil((reveal.charsPerSecond * REVEAL_TICK_MS) / 1000)
  const catchUp = Math.ceil((backlog.length * REVEAL_TICK_MS) / reveal.maxLagMs)
  let n = Math.min(backlog.length, Math.max(steady, catchUp))
  const code = backlog.charCodeAt(n - 1)
  if (n < backlog.length && code >= 0xd800 && code <= 0xdbff) n += 1
  return n
}

let nextId = 0
const newId = () => `m${++nextId}`
/** Identifica la consulta vigente: una respuesta de una consulta anterior se descarta. */
let currentRequest = 0

export const useChatStore = create<ChatState>((set, get) => {
  async function run(query: string, history: ChatTurn[]) {
    const request = ++currentRequest
    /** Mensaje que se está escribiendo; se crea con el primer trozo (RF-43.2). */
    let writing: string | null = null
    const update = (fn: (m: ChatMessage) => ChatMessage) =>
      set((s) => ({ messages: s.messages.map((m) => (m.id === writing ? fn(m) : m)) }))

    /** Añade texto al mensaje en curso; con el primero lo crea. */
    const show = (text: string) => {
      if (writing === null) {
        writing = newId()
        const message: ChatMessage = { id: writing, role: 'assistant', text, places: [], state: 'streaming' }
        set((s) => ({ messages: [...s.messages, message] }))
      } else {
        update((m) => ({ ...m, text: m.text + text }))
      }
    }

    // Texto recibido que aún no se mostró, y el temporizador que lo va mostrando (RF-43.16).
    const instant = reveal.charsPerSecond <= 0 || reducedMotion()
    let backlog = ''
    let timer: ReturnType<typeof setInterval> | null = null
    let onDrained: (() => void) | null = null
    const stop = () => {
      if (timer) clearInterval(timer)
      timer = null
      onDrained?.()
      onDrained = null
    }
    const step = () => {
      if (request !== currentRequest) return stop()
      const n = nextSlice(backlog)
      show(backlog.slice(0, n))
      backlog = backlog.slice(n)
      if (!backlog) stop()
    }
    /** Muestra de golpe lo que quede (al cortarse la respuesta). */
    const flush = () => {
      if (backlog) show(backlog)
      backlog = ''
      stop()
    }
    const drained = () => (backlog ? new Promise<void>((resolve) => (onDrained = resolve)) : Promise.resolve())

    const onDelta = (text: string) => {
      if (request !== currentRequest || !text) return
      if (instant) return show(text)
      backlog += text
      if (timer) return
      step() // el primer paso sale ya: «escribiendo…» se cambia por el mensaje sin esperar
      if (backlog) timer = setInterval(step, REVEAL_TICK_MS)
    }

    try {
      const response = await sendChatQuery(query, history, onDelta)
      // Las tarjetas y el fin de la respuesta esperan a que se haya mostrado todo el texto.
      await drained()
      if (request !== currentRequest) return
      const message: ChatMessage = {
        id: writing ?? newId(),
        role: 'assistant',
        // El texto final manda sobre la suma de trozos (RF-43.5).
        text: response.answer,
        // Se guardan todos; `AssistantMessage` omite al mostrar los que el mapa no conoce (RF-05.18, RF-28.14).
        // Llegan al terminar (RF-43.3).
        places: response.locations,
        ...(response.route ? { route: response.route } : {}),
      }
      set((s) => ({
        messages: writing ? s.messages.map((m) => (m.id === writing ? message : m)) : [...s.messages, message],
        status: 'idle',
        error: null,
      }))
    } catch (error) {
      if (request !== currentRequest) return stop()
      flush()
      if (writing !== null) {
        // Se conserva lo recibido, marcado como incompleto (RF-43.10).
        update((m) => (m.role === 'assistant' ? { ...m, state: 'incomplete' } : m))
        set({ status: 'error', error: CUT_ERROR })
      } else {
        const readable = error instanceof ApiError || error instanceof StreamCutError
        set({ status: 'error', error: readable ? error.message : GENERIC_ERROR })
      }
    }
  }

  return {
    messages: [],
    status: 'idle',
    error: null,
    lastQuery: null,
    lastHistory: [],
    send: async (text) => {
      const query = normalizeQuery(text)
      if (!query || get().status === 'sending') return
      const history = historyOf(get().messages)
      set((s) => ({
        messages: [...s.messages, { id: newId(), role: 'user', text: query }],
        status: 'sending',
        error: null,
        lastQuery: query,
        lastHistory: history,
      }))
      await run(query, history)
    },
    retry: async () => {
      const { status, lastQuery, lastHistory } = get()
      if (status !== 'error' || !lastQuery) return
      // La respuesta incompleta se reemplaza por la nueva, no se acumula (RF-43.10).
      set((s) => ({
        messages: s.messages.filter((m) => m.role === 'user' || m.state !== 'incomplete'),
        status: 'sending',
        error: null,
      }))
      await run(lastQuery, lastHistory)
    },
  }
})
