import { act } from '@testing-library/react'
import { ApiError } from '@/services/api/client'
import type { ChatResponse } from '../types'
import { HISTORY_SIZE, reveal, useChatStore } from './useChatStore'
import { seedPlaces } from '@/test/fixtures/places'

const sendChatQuery = vi.fn()
/** Historial que recibió el cliente en cada llamada (HU-42). */
const sentHistory = vi.fn()
/** Último `onDelta` que recibió el cliente, para simular los trozos (HU-43). */
let onDelta: (text: string) => void = () => {}
vi.mock('@/services/api/chatApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/api/chatApi')>()),
  sendChatQuery: (q: string, history: unknown, delta: (text: string) => void) => {
    sentHistory(history)
    onDelta = delta
    return sendChatQuery(q)
  },
}))

const reply = (over: Partial<ChatResponse> = {}): ChatResponse => ({
  answer: 'respuesta',
  locations: [],
  drawRoute: false,
  destination: null,
  route: null,
  ...over,
})

function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

describe('useChatStore', () => {
  beforeEach(() => {
    seedPlaces()
    sendChatQuery.mockReset()
    sentHistory.mockReset()
    useChatStore.setState({ messages: [], status: 'idle', error: null, lastQuery: null, lastHistory: [] })
  })

  it('RF-05.1 y RF-05.5: añade la pregunta y luego la respuesta, en orden', async () => {
    sendChatQuery.mockResolvedValue(reply({ answer: 'Está en la Av. Amézaga' }))
    await act(() => useChatStore.getState().send('  ¿Dónde está la cepre? '))
    const { messages, status } = useChatStore.getState()
    expect(sendChatQuery).toHaveBeenCalledWith('¿Dónde está la cepre?')
    expect(messages).toMatchObject([
      { role: 'user', text: '¿Dónde está la cepre?' },
      { role: 'assistant', text: 'Está en la Av. Amézaga', places: [] },
    ])
    expect(status).toBe('idle')
  })

  it('RF-46.10: la respuesta guarda su ruta', async () => {
    const route = { originId: null, destinationId: 'comedor-universitario' }
    sendChatQuery.mockResolvedValue(reply({ answer: 'Ruta', drawRoute: true, route }))
    await act(() => useChatStore.getState().send('¿Cómo llego al comedor?'))
    expect(useChatStore.getState().messages[1]).toMatchObject({ role: 'assistant', route })
  })

  it('RF-05.1: mientras espera, el mensaje del usuario ya está y el estado es sending', async () => {
    const d = deferred<ChatResponse>()
    sendChatQuery.mockReturnValue(d.promise)
    let pending!: Promise<void>
    act(() => {
      pending = useChatStore.getState().send('hola')
    })
    expect(useChatStore.getState().status).toBe('sending')
    expect(useChatStore.getState().messages).toHaveLength(1)
    await act(async () => {
      d.resolve(reply())
      await pending
    })
  })

  it('RF-05.3: una pregunta vacía no llama al cliente', async () => {
    await act(() => useChatStore.getState().send('   '))
    expect(sendChatQuery).not.toHaveBeenCalled()
    expect(useChatStore.getState().messages).toEqual([])
  })

  it('RF-05.4: con una consulta en curso no se envía otra', async () => {
    const d = deferred<ChatResponse>()
    sendChatQuery.mockReturnValue(d.promise)
    let first!: Promise<void>
    act(() => {
      first = useChatStore.getState().send('uno')
    })
    await act(() => useChatStore.getState().send('dos'))
    expect(sendChatQuery).toHaveBeenCalledTimes(1)
    expect(useChatStore.getState().messages).toHaveLength(1)
    await act(async () => {
      d.resolve(reply())
      await first
    })
  })

  it('RF-05.10: un fallo deja el mensaje legible del error', async () => {
    sendChatQuery.mockRejectedValue(new ApiError('network', 'POST http://x: fetch failed'))
    await act(() => useChatStore.getState().send('hola'))
    const { status, error, messages } = useChatStore.getState()
    expect(status).toBe('error')
    expect(error).toBe(
      'No pudimos conectarnos con el asistente. Revisa tu conexión e inténtalo de nuevo.',
    )
    expect(messages).toHaveLength(1)
  })

  it('RF-05.10: un error inesperado muestra el mensaje genérico, no el técnico', async () => {
    sendChatQuery.mockRejectedValue(new TypeError('x is not a function'))
    await act(() => useChatStore.getState().send('hola'))
    expect(useChatStore.getState().error).toBe('El asistente tuvo un problema. Inténtalo de nuevo.')
  })

  it('RF-05.11: reintentar repite la pregunta sin duplicar el mensaje del usuario', async () => {
    sendChatQuery.mockRejectedValueOnce(new ApiError('timeout', 'x'))
    await act(() => useChatStore.getState().send('hola'))
    sendChatQuery.mockResolvedValueOnce(reply({ answer: 'ya' }))
    await act(() => useChatStore.getState().retry())
    expect(sendChatQuery).toHaveBeenCalledTimes(2)
    expect(sendChatQuery).toHaveBeenLastCalledWith('hola')
    const { messages, status, error } = useChatStore.getState()
    expect(messages.map((m) => m.role)).toEqual(['user', 'assistant'])
    expect(status).toBe('idle')
    expect(error).toBeNull()
  })

  it('RF-05.11: sin error, reintentar no hace nada', async () => {
    await act(() => useChatStore.getState().retry())
    expect(sendChatQuery).not.toHaveBeenCalled()
  })

  it('RF-05.10: tras un error se puede enviar otra pregunta', async () => {
    sendChatQuery.mockRejectedValueOnce(new ApiError('timeout', 'x'))
    await act(() => useChatStore.getState().send('uno'))
    sendChatQuery.mockResolvedValueOnce(reply())
    await act(() => useChatStore.getState().send('dos'))
    expect(useChatStore.getState().messages.map((m) => m.role)).toEqual(['user', 'user', 'assistant'])
  })

  it('RF-28.14: guarda todas las ubicaciones de la respuesta, también las que el mapa aún no conoce, y conserva el orden', async () => {
    sendChatQuery.mockResolvedValue(
      reply({
        locations: [
          { id: 'biblioteca-central', name: 'Biblioteca Central Pedro Zulen' },
          { id: 'no-existe', name: 'Fantasma' },
          { id: 'fisi', name: 'FISI' },
        ],
      }),
    )
    await act(() => useChatStore.getState().send('lugares'))
    const last = useChatStore.getState().messages.at(-1)
    expect(last?.role === 'assistant' && last.places.map((p) => p.id)).toEqual(['biblioteca-central', 'no-existe', 'fisi'])
  })

  it('RF-05.23: la conversación vive en el store y no depende de la pantalla', async () => {
    sendChatQuery.mockResolvedValue(reply())
    await act(() => useChatStore.getState().send('hola'))
    expect(useChatStore.getState().messages).toHaveLength(2)
  })

  describe('HU-42: conversación', () => {
    async function ask(question: string, answer = `respuesta a ${question}`) {
      sendChatQuery.mockResolvedValueOnce(reply({ answer }))
      await act(() => useChatStore.getState().send(question))
    }

    it('RF-42.1: la primera pregunta va sin historial; las siguientes, con los mensajes anteriores en orden', async () => {
      await ask('¿Dónde queda la Biblioteca Central?', 'En la Av. Amézaga')
      await ask('¿Y a qué hora abre?')
      expect(sentHistory.mock.calls[0][0]).toEqual([])
      expect(sentHistory.mock.calls[1][0]).toEqual([
        { role: 'user', text: '¿Dónde queda la Biblioteca Central?' },
        { role: 'assistant', text: 'En la Av. Amézaga' },
      ])
    })

    it('RF-42.1: envía como mucho los últimos 6 mensajes', async () => {
      for (const q of ['p1', 'p2', 'p3', 'p4']) await ask(q)
      await ask('p5')
      const history = sentHistory.mock.calls.at(-1)![0] as { text: string }[]
      expect(history).toHaveLength(HISTORY_SIZE)
      expect(history.map((m) => m.text)).toEqual([
        'p2', 'respuesta a p2', 'p3', 'respuesta a p3', 'p4', 'respuesta a p4',
      ])
    })

    it('RF-42.2: el reintento reenvía el mismo historial y el error no entra en la conversación', async () => {
      await ask('¿Dónde queda la Biblioteca Central?', 'En la Av. Amézaga')
      sendChatQuery.mockRejectedValueOnce(new ApiError('network', 'Sin conexión'))
      await act(() => useChatStore.getState().send('¿Y a qué hora abre?'))
      sendChatQuery.mockResolvedValueOnce(reply())
      await act(() => useChatStore.getState().retry())
      const [first, retried] = sentHistory.mock.calls.slice(1).map((c) => c[0])
      expect(retried).toEqual(first)
      expect(retried).toHaveLength(2)
      expect(JSON.stringify(retried)).not.toContain('Sin conexión')
    })

    it('RF-42.3: la conversación vive solo en memoria (no se guarda en el navegador)', async () => {
      const setItem = vi.spyOn(Storage.prototype, 'setItem')
      await ask('¿Dónde queda la Biblioteca Central?')
      await ask('¿Y a qué hora abre?')
      expect(setItem).not.toHaveBeenCalled()
      setItem.mockRestore()
    })
  })

  describe('HU-43: respuesta por partes', () => {
    const assistant = () => useChatStore.getState().messages.filter((m) => m.role === 'assistant')
    // Aquí se prueba qué se muestra, no a qué ritmo: el texto aparece al instante.
    beforeEach(() => {
      reveal.charsPerSecond = 0
    })
    afterEach(() => {
      reveal.charsPerSecond = 70
    })

    it('RF-43.2 y RF-43.6: el primer trozo crea el mensaje en curso y sigue sin poder enviarse otra pregunta', async () => {
      const d = deferred<ChatResponse>()
      sendChatQuery.mockReturnValue(d.promise)
      let pending!: Promise<void>
      act(() => {
        pending = useChatStore.getState().send('biblioteca')
      })
      expect(assistant()).toEqual([])
      act(() => onDelta('La Biblioteca '))
      act(() => onDelta('queda aquí.'))
      expect(assistant()).toMatchObject([{ text: 'La Biblioteca queda aquí.', places: [], state: 'streaming' }])
      expect(useChatStore.getState().status).toBe('sending')
      await act(() => useChatStore.getState().send('otra'))
      expect(sendChatQuery).toHaveBeenCalledTimes(1)
      d.resolve(reply())
      await act(() => pending)
    })

    it('RF-43.3 y RF-43.5: al terminar, el texto final reemplaza al acumulado y llegan los lugares', async () => {
      const d = deferred<ChatResponse>()
      sendChatQuery.mockReturnValue(d.promise)
      let pending!: Promise<void>
      act(() => {
        pending = useChatStore.getState().send('biblioteca')
      })
      act(() => onDelta(' La Biblioteca queda aquí. '))
      const places = [{ id: 'biblioteca-central', name: 'Biblioteca Central' }]
      d.resolve(reply({ answer: 'La Biblioteca queda aquí. Toca "Ver en mapa".', locations: places }))
      await act(() => pending)
      expect(assistant()).toHaveLength(1)
      expect(assistant()[0]).toEqual({
        id: expect.any(String),
        role: 'assistant',
        text: 'La Biblioteca queda aquí. Toca "Ver en mapa".',
        places,
      })
    })

    it('RF-43.10: si se corta a mitad, queda el texto marcado como incompleto con su error', async () => {
      const d = deferred<ChatResponse>()
      sendChatQuery.mockReturnValue(d.promise)
      let pending!: Promise<void>
      act(() => {
        pending = useChatStore.getState().send('biblioteca')
      })
      act(() => onDelta('La Biblioteca '))
      d.reject(new ApiError('network', 'cortado'))
      await act(() => pending)
      expect(assistant()).toMatchObject([{ text: 'La Biblioteca ', state: 'incomplete' }])
      expect(useChatStore.getState()).toMatchObject({ status: 'error', error: 'La respuesta se cortó. Inténtalo de nuevo.' })
    })

    it('RF-43.9: si falla antes del primer trozo, el error es el de siempre y no hay mensaje', async () => {
      sendChatQuery.mockRejectedValue(new ApiError('timeout', 'x'))
      await act(() => useChatStore.getState().send('biblioteca'))
      expect(assistant()).toEqual([])
      expect(useChatStore.getState().error).toBe('El asistente tardó demasiado en responder. Inténtalo de nuevo.')
    })

    it('RF-43.10 y RF-43.11: reintentar reemplaza la incompleta y no la envía como conversación', async () => {
      sendChatQuery.mockResolvedValueOnce(reply({ answer: 'En la Av. Amézaga' }))
      await act(() => useChatStore.getState().send('¿Dónde queda la Biblioteca Central?'))
      const d = deferred<ChatResponse>()
      sendChatQuery.mockReturnValueOnce(d.promise)
      let pending!: Promise<void>
      act(() => {
        pending = useChatStore.getState().send('¿Y a qué hora abre?')
      })
      act(() => onDelta('Abre a'))
      d.reject(new Error('cortado'))
      await act(() => pending)

      sendChatQuery.mockResolvedValueOnce(reply({ answer: 'Abre a las 8.' }))
      await act(() => useChatStore.getState().retry())
      expect(assistant().map((m) => m.text)).toEqual(['En la Av. Amézaga', 'Abre a las 8.'])

      sendChatQuery.mockResolvedValueOnce(reply())
      await act(() => useChatStore.getState().send('¿Y los sábados?'))
      const history = sentHistory.mock.calls.at(-1)![0] as { text: string }[]
      expect(history.map((m) => m.text)).not.toContain('Abre a')
    })

    it('RF-43.11: una respuesta incompleta no se envía como conversación', async () => {
      const d = deferred<ChatResponse>()
      sendChatQuery.mockReturnValueOnce(d.promise)
      let pending!: Promise<void>
      act(() => {
        pending = useChatStore.getState().send('biblioteca')
      })
      act(() => onDelta('La Bibl'))
      d.reject(new Error('cortado'))
      await act(() => pending)
      sendChatQuery.mockResolvedValueOnce(reply())
      await act(() => useChatStore.getState().send('otra'))
      expect(sentHistory.mock.calls.at(-1)![0]).toEqual([{ role: 'user', text: 'biblioteca' }])
    })
  })

  describe('RF-43.16: el texto se muestra a ritmo constante', () => {
    const shown = () => useChatStore.getState().messages.find((m) => m.role === 'assistant')
    beforeEach(() => vi.useFakeTimers())
    afterEach(() => vi.useRealTimers())

    async function start() {
      const d = deferred<ChatResponse>()
      sendChatQuery.mockReturnValue(d.promise)
      let pending!: Promise<void>
      act(() => {
        pending = useChatStore.getState().send('biblioteca')
      })
      return { d, finish: () => act(() => pending) }
    }

    it('un trozo grande no aparece de golpe: sale a unos 70 caracteres por segundo', async () => {
      const { d, finish } = await start()
      const text = 'La Biblioteca Central queda en la Av. Amézaga 375, frente a la Plaza Cívica.' // 77 caracteres
      act(() => onDelta(text))
      const first = shown()!.text.length
      expect(first).toBeGreaterThan(0)
      expect(first).toBeLessThan(5)
      await act(() => vi.advanceTimersByTimeAsync(300))
      expect(shown()!.text.length).toBeGreaterThan(15)
      expect(shown()!.text.length).toBeLessThan(40)
      await act(() => vi.advanceTimersByTimeAsync(2000))
      expect(shown()!.text).toBe(text)
      d.resolve(reply({ answer: text }))
      await finish()
    })

    it('si se acumula mucho texto, acelera para no ir más de ~1,5 s por detrás', async () => {
      const { d, finish } = await start()
      act(() => onDelta('x'.repeat(1000)))
      await act(() => vi.advanceTimersByTimeAsync(1600))
      expect(shown()!.text.length).toBeGreaterThan(600)
      d.resolve(reply({ answer: 'x'.repeat(1000) }))
      await act(() => vi.runAllTimersAsync())
      await finish()
    })

    it('las tarjetas y el fin de la respuesta esperan a que se haya mostrado todo', async () => {
      const { d, finish } = await start()
      act(() => onDelta('La Biblioteca Central queda aquí.'))
      const places = [{ id: 'biblioteca-central', name: 'Biblioteca Central' }]
      d.resolve(reply({ answer: 'La Biblioteca Central queda aquí. Toca "Ver en mapa".', locations: places }))
      await act(() => vi.advanceTimersByTimeAsync(60))
      expect(useChatStore.getState().status).toBe('sending')
      expect(shown()).toMatchObject({ places: [], state: 'streaming' })
      await act(() => vi.runAllTimersAsync())
      await finish()
      expect(useChatStore.getState().status).toBe('idle')
      expect(shown()).toEqual(expect.objectContaining({ text: 'La Biblioteca Central queda aquí. Toca "Ver en mapa".', places }))
      expect(shown()).not.toHaveProperty('state')
    })

    it('si se corta, muestra de una vez todo lo recibido y lo marca incompleto', async () => {
      const { d, finish } = await start()
      act(() => onDelta('La Biblioteca Central queda en la Av. Amézaga'))
      d.reject(new ApiError('network', 'cortado'))
      await finish()
      expect(shown()).toMatchObject({ text: 'La Biblioteca Central queda en la Av. Amézaga', state: 'incomplete' })
    })

    it('con «reducir movimiento» el texto aparece al instante', async () => {
      const matchMedia = vi.fn().mockReturnValue({ matches: true })
      vi.stubGlobal('matchMedia', matchMedia)
      const { d, finish } = await start()
      act(() => onDelta('La Biblioteca Central queda aquí.'))
      expect(shown()!.text).toBe('La Biblioteca Central queda aquí.')
      expect(matchMedia).toHaveBeenCalledWith('(prefers-reduced-motion: reduce)')
      d.resolve(reply())
      await finish()
      vi.unstubAllGlobals()
    })

    it('no parte un emoji en dos', async () => {
      const { d, finish } = await start()
      act(() => onDelta('ab😀cd'))
      for (let i = 0; i < 4; i++) {
        expect(shown()!.text).not.toMatch(/[\uD800-\uDBFF]$/)
        await act(() => vi.advanceTimersByTimeAsync(30))
      }
      d.resolve(reply({ answer: 'ab😀cd' }))
      await act(() => vi.runAllTimersAsync())
      await finish()
    })
  })
})
