import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Config } from '@/config'
import { ApiError } from './client'
import { sendChatQuery, StreamCutError } from './chatApi'

vi.mock('@/config', () => ({
  Config: {
    api: { baseUrl: 'http://api.test', timeoutMs: 30_000, useMockChat: false },
    dev: { enableLogs: false },
  },
}))

const config = Config as unknown as { api: { useMockChat: boolean } }
const fetchMock = vi.fn()

/** El backend responde por partes (HU-43): un trozo con el texto y el evento final. */
function ndjson(...events: unknown[]) {
  return new Response(events.map((e) => JSON.stringify(e)).join('\n') + '\n', { status: 200 })
}

function backend(body: unknown) {
  fetchMock.mockImplementation(() => Promise.resolve(ndjson({ type: 'done', response: body })))
}

describe('sendChatQuery', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
    config.api.useMockChat = false
  })
  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('RF-04.14 y RF-43.13: hace POST a /api/chat/stream con { query }', async () => {
    backend({ answer: 'hola', locations: [] })
    await sendChatQuery('¿Dónde queda la biblioteca?')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('http://api.test/api/chat/stream')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toEqual({ query: '¿Dónde queda la biblioteca?' })
  })

  it('RF-42.12: sin historial el cuerpo es solo { query }', async () => {
    backend({ answer: 'hola', locations: [] })
    await sendChatQuery('hola', [])
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ query: 'hola' })
  })

  it('RF-42.1: con historial lo envía junto a la pregunta', async () => {
    backend({ answer: 'hola', locations: [] })
    const history = [
      { role: 'user' as const, text: '¿Dónde queda la Biblioteca Central?' },
      { role: 'assistant' as const, text: 'En la Av. Amézaga' },
    ]
    await sendChatQuery('¿Y a qué hora abre?', history)
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ query: '¿Y a qué hora abre?', history })
  })

  it('RF-04.15: pasa draw_route y destination a camelCase', async () => {
    backend({
      answer: 'Te guío',
      locations: [{ id: 'rectorado', name: 'Rectorado', schedule: 'Lun–Vie' }],
      draw_route: true,
      destination: { latitude: -12.05, longitude: -77.08 },
    })
    expect(await sendChatQuery('ruta')).toEqual({
      answer: 'Te guío',
      locations: [{ id: 'rectorado', name: 'Rectorado', schedule: 'Lun–Vie' }],
      drawRoute: true,
      destination: { latitude: -12.05, longitude: -77.08 },
      route: null,
    })
  })

  it('RF-46.2: pasa route con origen y destino', async () => {
    backend({ answer: 'x', route: { origin: 'biblioteca-central', destination: 'comedor' }, draw_route: true })
    expect((await sendChatQuery('x')).route).toEqual({ originId: 'biblioteca-central', destinationId: 'comedor' })
    backend({ answer: 'x', route: { origin: null, destination: 'comedor' }, draw_route: true })
    expect((await sendChatQuery('x')).route).toEqual({ originId: null, destinationId: 'comedor' })
    backend({ answer: 'x' })
    expect((await sendChatQuery('x')).route).toBeNull()
  })

  it('RF-04.15: sin draw_route ni destination usa false y null', async () => {
    backend({ answer: 'x', locations: [] })
    const res = await sendChatQuery('x')
    expect(res.drawRoute).toBe(false)
    expect(res.destination).toBeNull()
  })

  it('RF-04.16: sin locations devuelve una lista vacía', async () => {
    backend({ answer: 'x' })
    expect((await sendChatQuery('x')).locations).toEqual([])
  })

  it('RF-04.16: un schedule nulo deja el lugar sin horario', async () => {
    backend({ answer: 'x', locations: [{ id: 'a', name: 'A', schedule: null }] })
    const [place] = (await sendChatQuery('x')).locations
    expect(place.schedule).toBeUndefined()
  })

  it('RF-04.17: sin answer de texto falla con tipo invalid', async () => {
    backend({ locations: [] })
    await expect(sendChatQuery('x')).rejects.toMatchObject({ kind: 'invalid' })
    backend({ answer: 42 })
    await expect(sendChatQuery('x')).rejects.toBeInstanceOf(ApiError)
    backend(null)
    await expect(sendChatQuery('x')).rejects.toMatchObject({ kind: 'invalid' })
  })

  it('RF-04.18: con el mock activo no hace peticiones de red', async () => {
    config.api.useMockChat = true
    vi.useFakeTimers()
    const pending = sendChatQuery('biblioteca')
    await vi.runAllTimersAsync()
    await pending
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('RF-04.19 y escenario 5 de HU-43: con el mock activo empieza a los 700 ms y llega por partes', async () => {
    config.api.useMockChat = true
    vi.useFakeTimers()
    const parts: string[] = []
    const pending = sendChatQuery('biblioteca', [], (t) => parts.push(t))
    await vi.advanceTimersByTimeAsync(699)
    expect(parts).toEqual([])
    await vi.advanceTimersByTimeAsync(1)
    expect(parts).toHaveLength(1)
    await vi.runAllTimersAsync()
    const response = await pending
    expect(parts.length).toBeGreaterThan(1)
    expect(parts.join('')).toBe(response.answer)
  })

  it('RF-43.1: entrega cada trozo y resuelve con la respuesta final', async () => {
    fetchMock.mockResolvedValue(
      ndjson(
        { type: 'delta', text: 'La Biblioteca ' },
        { type: 'delta', text: 'queda aquí. ' },
        { type: 'done', response: { answer: 'La Biblioteca queda aquí. Toca "Ver en mapa".', locations: [] } },
      ),
    )
    const parts: string[] = []
    const response = await sendChatQuery('biblioteca', [], (t) => parts.push(t))
    expect(parts).toEqual(['La Biblioteca ', 'queda aquí. '])
    expect(response.answer).toBe('La Biblioteca queda aquí. Toca "Ver en mapa".')
  })

  it('RF-43.10: un evento de error a mitad da StreamCutError con un mensaje legible', async () => {
    fetchMock.mockResolvedValue(ndjson({ type: 'delta', text: 'La ' }, { type: 'error', message: 'La respuesta se cortó.' }))
    const parts: string[] = []
    const error = await sendChatQuery('x', [], (t) => parts.push(t)).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(StreamCutError)
    expect((error as Error).message).toBe('La respuesta se cortó. Inténtalo de nuevo.')
    expect(parts).toEqual(['La '])
  })

  it('RF-43.10: un flujo que termina sin «done» también es una respuesta cortada', async () => {
    fetchMock.mockResolvedValue(ndjson({ type: 'delta', text: 'La ' }))
    await expect(sendChatQuery('x')).rejects.toBeInstanceOf(StreamCutError)
  })
})
