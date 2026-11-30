import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Config } from '@/config'
import { ApiError, apiClient, userMessageFor } from './client'

vi.mock('@/config', () => ({
  Config: {
    api: { baseUrl: 'http://api.test', timeoutMs: 30_000, useMockChat: false },
    dev: { enableLogs: false },
  },
}))

const config = Config as unknown as { dev: { enableLogs: boolean } }

function jsonResponse(body: unknown, init: ResponseInit = {}) {
  return new Response(JSON.stringify(body), { status: 200, ...init })
}

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise
  } catch (error) {
    return error as ApiError
  }
  throw new Error('se esperaba un error')
}

describe('apiClient.post', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
    config.dev.enableLogs = false
  })
  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('RF-04.6: envía el cuerpo como JSON con Content-Type', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ ok: true }))
    await apiClient.post('/api/chat', { query: 'hola' })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('http://api.test/api/chat')
    expect(init.method).toBe('POST')
    expect(init.headers).toMatchObject({ 'Content-Type': 'application/json' })
    expect(init.body).toBe(JSON.stringify({ query: 'hola' }))
  })

  it('RF-04.7: devuelve el JSON de una respuesta 2xx', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ answer: 'x' }))
    expect(await apiClient.post('/api/chat', {})).toEqual({ answer: 'x' })
  })

  it('RF-04.8: cancela a los 30 s y falla con tipo timeout', async () => {
    vi.useFakeTimers()
    fetchMock.mockImplementation(
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => {
          init.signal?.addEventListener('abort', () =>
            reject(new DOMException('aborted', 'AbortError')),
          )
        }),
    )
    const pending = failure(apiClient.post('/api/chat', {}))
    await vi.advanceTimersByTimeAsync(29_999)
    expect(vi.getTimerCount()).toBe(1)
    await vi.advanceTimersByTimeAsync(1)
    const error = await pending
    expect(error).toBeInstanceOf(ApiError)
    expect(error.kind).toBe('timeout')
  })

  it('RF-04.9: sin conexión falla con tipo network', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    expect((await failure(apiClient.post('/api/chat', {}))).kind).toBe('network')
  })

  it('RF-04.10: un estado no 2xx falla con tipo http y conserva el estado', async () => {
    fetchMock.mockResolvedValue(new Response('boom', { status: 500 }))
    const error = await failure(apiClient.post('/api/chat', {}))
    expect(error.kind).toBe('http')
    expect(error.status).toBe(500)
  })

  it('RF-04.11: un cuerpo que no es JSON falla con tipo invalid', async () => {
    fetchMock.mockResolvedValue(new Response('<html>', { status: 200 }))
    expect((await failure(apiClient.post('/api/chat', {}))).kind).toBe('invalid')
  })

  it('RF-04.13: no deja temporizadores activos al terminar', async () => {
    vi.useFakeTimers()
    fetchMock.mockResolvedValue(jsonResponse({}))
    await apiClient.post('/api/chat', {})
    expect(vi.getTimerCount()).toBe(0)
    fetchMock.mockResolvedValue(new Response('', { status: 500 }))
    await failure(apiClient.post('/api/chat', {}))
    expect(vi.getTimerCount()).toBe(0)
  })
})

describe('mensajes de error', () => {
  it('RF-04.12: textos en español por tipo y estado', () => {
    expect(userMessageFor('network')).toBe(
      'No pudimos conectarnos con el asistente. Revisa tu conexión e inténtalo de nuevo.',
    )
    expect(userMessageFor('timeout')).toBe('El asistente tardó demasiado en responder. Inténtalo de nuevo.')
    expect(userMessageFor('http', 503)).toBe('El asistente no está disponible por ahora. Inténtalo en unos minutos.')
    expect(userMessageFor('http', 422)).toBe('Tu pregunta no es válida. Escríbela con entre 1 y 1000 caracteres.')
    expect(userMessageFor('http', 500)).toBe('El asistente tuvo un problema. Inténtalo de nuevo.')
    expect(userMessageFor('http', 404)).toBe('El asistente tuvo un problema. Inténtalo de nuevo.')
    expect(userMessageFor('invalid')).toBe('El asistente tuvo un problema. Inténtalo de nuevo.')
  })

  it('RF-04.12 y RF-04.24: el mensaje no trae estado ni dirección; el detalle sí', () => {
    const error = new ApiError('http', 'POST http://api.test/api/chat: 503 Service Unavailable', 503)
    expect(error.message).not.toMatch(/503|http|api\.test/i)
    expect(error.detail).toContain('503')
    expect(error.detail).toContain('http://api.test/api/chat')
  })
})

describe('logs de red', () => {
  const fetchMock = vi.fn()

  beforeEach(() => vi.stubGlobal('fetch', fetchMock))
  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    config.dev.enableLogs = false
  })

  it('RF-04.23: con logs activos escribe método, dirección, estado y duración', async () => {
    config.dev.enableLogs = true
    const log = vi.spyOn(console, 'log').mockImplementation(() => {})
    fetchMock.mockResolvedValue(jsonResponse({}))
    await apiClient.post('/api/chat', {})
    expect(log).toHaveBeenCalledWith('[api]', 'POST', 'http://api.test/api/chat', 200, expect.stringMatching(/^\d+ms$/))
  })

  it('RF-04.24: con logs activos, el detalle técnico del fallo va a la consola', async () => {
    config.dev.enableLogs = true
    vi.spyOn(console, 'log').mockImplementation(() => {})
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    fetchMock.mockResolvedValue(new Response('', { status: 503, statusText: 'Service Unavailable' }))
    await failure(apiClient.post('/api/chat', {}))
    expect(warn).toHaveBeenCalledWith('[api]', 'http', expect.stringContaining('503'))
  })

  it('RF-04.23: con logs apagados no escribe nada', async () => {
    const log = vi.spyOn(console, 'log').mockImplementation(() => {})
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    fetchMock.mockResolvedValueOnce(jsonResponse({}))
    await apiClient.post('/api/chat', {})
    fetchMock.mockResolvedValueOnce(new Response('', { status: 500 }))
    await failure(apiClient.post('/api/chat', {}))
    expect(log).not.toHaveBeenCalled()
    expect(warn).not.toHaveBeenCalled()
  })
})

describe('apiClient (HU-26)', () => {
  const fetchMock = vi.fn()
  beforeEach(() => vi.stubGlobal('fetch', fetchMock))
  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    config.dev.enableLogs = false
  })

  it('get hace GET sin cuerpo y envía las cabeceras recibidas', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ ok: true }))
    await apiClient.get('/api/auth/me', { Authorization: 'Bearer t' })
    const [, init] = fetchMock.mock.calls[0]
    expect(init.method).toBe('GET')
    expect(init.body).toBeUndefined()
    expect(init.headers).toEqual({ Authorization: 'Bearer t' })
  })

  it('RF-26.6: un 429 expone Retry-After como retryAfterSeconds', async () => {
    fetchMock.mockResolvedValue(new Response('{}', { status: 429, headers: { 'Retry-After': '120' } }))
    const error = await failure(apiClient.post('/x', {}))
    expect(error.retryAfterSeconds).toBe(120)
  })

  it('RF-26.10: los logs de desarrollo no incluyen la contraseña ni el token', async () => {
    config.dev.enableLogs = true
    const log = vi.spyOn(console, 'log').mockImplementation(() => {})
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    fetchMock.mockResolvedValue(new Response('{}', { status: 401 }))
    await failure(apiClient.post('/api/auth/login', { username: 'a', password: 'clave-secreta' }, { Authorization: 'Bearer tok-secreto' }))
    const written = JSON.stringify([...log.mock.calls, ...warn.mock.calls])
    expect(written).not.toContain('clave-secreta')
    expect(written).not.toContain('tok-secreto')
  })
})

describe('apiClient · administración (HU-31)', () => {
  const fetchMock = vi.fn()
  beforeEach(() => vi.stubGlobal('fetch', fetchMock))
  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
  })

  it('RF-31.34: PUT envía el cuerpo como JSON', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ ok: true }))
    await apiClient.put('/api/admin/places/fisi', { name: 'X' })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('http://api.test/api/admin/places/fisi')
    expect(init.method).toBe('PUT')
    expect(init.headers).toMatchObject({ 'Content-Type': 'application/json' })
    expect(init.body).toBe(JSON.stringify({ name: 'X' }))
  })

  it('RF-31.34: DELETE no lleva cuerpo y una respuesta 204 devuelve undefined', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }))
    await expect(apiClient.delete('/api/admin/place-categories/x')).resolves.toBeUndefined()
    const init = fetchMock.mock.calls[0][1]
    expect(init.method).toBe('DELETE')
    expect(init.body).toBeUndefined()
  })

  it('RF-31.17: el error HTTP conserva el cuerpo JSON (el detail de un 422)', async () => {
    const detail = [{ loc: ['body', 'email'], msg: 'Debe ser un correo válido.' }]
    fetchMock.mockResolvedValue(jsonResponse({ detail }, { status: 422 }))
    const error = await failure(apiClient.put('/x', {}))
    expect(error.status).toBe(422)
    expect(error.body).toEqual({ detail })
  })

  it('un error sin cuerpo JSON no rompe: body queda vacío', async () => {
    fetchMock.mockResolvedValue(new Response('boom', { status: 500 }))
    const error = await failure(apiClient.get('/x'))
    expect(error.status).toBe(500)
    expect(error.body).toBeUndefined()
  })

  it('RF-31.33: fresh pide revalidar (cache: no-cache); sin fresh no cambia nada', async () => {
    fetchMock.mockImplementation(() => Promise.resolve(jsonResponse([])))
    await apiClient.get('/api/places', undefined, { fresh: true })
    await apiClient.get('/api/places')
    expect(fetchMock.mock.calls[0][1].cache).toBe('no-cache')
    expect(fetchMock.mock.calls[1][1].cache).toBeUndefined()
  })
})

describe('apiClient.postStream (HU-43)', () => {
  const fetchMock = vi.fn()
  const encoder = new TextEncoder()

  /** Respuesta cuyo cuerpo se va llenando desde el test. */
  function streamResponse() {
    let controller!: ReadableStreamDefaultController<Uint8Array>
    const body = new ReadableStream<Uint8Array>({ start: (c) => void (controller = c) })
    return {
      response: new Response(body, { status: 200, headers: { 'Content-Type': 'application/x-ndjson' } }),
      push: (text: string) => controller.enqueue(encoder.encode(text)),
      close: () => controller.close(),
      fail: (error: unknown) => controller.error(error),
    }
  }

  beforeEach(() => vi.stubGlobal('fetch', fetchMock))
  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('RF-43.1: entrega cada línea JSON en orden, aunque una línea llegue partida en dos trozos', async () => {
    const s = streamResponse()
    fetchMock.mockResolvedValue(s.response)
    const lines: unknown[] = []
    const done = apiClient.postStream('/api/chat/stream', { query: 'hola' }, (v) => lines.push(v))
    s.push('{"type":"delta","text":"Ho')
    s.push('la"}\n{"type":"done"}\n')
    s.close()
    await done
    expect(lines).toEqual([{ type: 'delta', text: 'Hola' }, { type: 'done' }])
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('http://api.test/api/chat/stream')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toEqual({ query: 'hola' })
  })

  it('RF-43.9: un error HTTP antes de empezar da el mismo ApiError que una petición normal', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ detail: 'vacía' }, { status: 503 }))
    const error = await failure(apiClient.postStream('/api/chat/stream', {}, () => {}))
    expect(error.kind).toBe('http')
    expect(error.status).toBe(503)
    expect(error.message).toBe(userMessageFor('http', 503))
  })

  it('RF-43.10: un corte de red a mitad da un error de red', async () => {
    const s = streamResponse()
    fetchMock.mockResolvedValue(s.response)
    const lines: unknown[] = []
    const done = apiClient.postStream('/api/chat/stream', {}, (v) => lines.push(v))
    s.push('{"type":"delta","text":"Hola"}\n')
    await vi.waitFor(() => expect(lines).toHaveLength(1))
    s.fail(new TypeError('network'))
    const error = await failure(done)
    expect(error.kind).toBe('network')
    expect(lines).toEqual([{ type: 'delta', text: 'Hola' }])
  })

  it('RF-43.12: sin datos durante el tiempo de inactividad se corta; los trozos reinician el tiempo', async () => {
    vi.useFakeTimers()
    const s = streamResponse()
    fetchMock.mockImplementation((_url, init: RequestInit) => {
      init.signal?.addEventListener('abort', () => s.fail(new DOMException('aborted', 'AbortError')))
      return Promise.resolve(s.response)
    })
    const lines: unknown[] = []
    const done = apiClient.postStream('/api/chat/stream', {}, (v) => lines.push(v), { idleMs: 1000 })
    const result = failure(done)
    await vi.advanceTimersByTimeAsync(800)
    s.push('{"n":1}\n')
    await vi.advanceTimersByTimeAsync(800) // 1600 ms en total, pero solo 800 desde el último trozo
    expect(lines).toEqual([{ n: 1 }])
    await vi.advanceTimersByTimeAsync(300)
    expect((await result).kind).toBe('timeout')
  })

  it('una línea que no es JSON da un error de respuesta inválida', async () => {
    const s = streamResponse()
    fetchMock.mockResolvedValue(s.response)
    const done = apiClient.postStream('/api/chat/stream', {}, () => {})
    s.push('no es json\n')
    s.close()
    expect((await failure(done)).kind).toBe('invalid')
  })
})
