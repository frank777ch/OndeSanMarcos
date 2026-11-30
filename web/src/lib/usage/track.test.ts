import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { UsageBatch } from '@/services/api/usageApi'
import { createTracker, MAX_BATCH, tabSessionId, type UsageEvent } from './track'

const okSend = () => vi.fn((_batch: UsageBatch) => Promise.resolve())

const visit: UsageEvent = { kind: 'visit' }

describe('createTracker', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('RF-41.7: junta los eventos y los envía en un lote a los 5 s', () => {
    const send = okSend()
    const t = createTracker({ send, enabled: true, sessionId: () => 's1' })
    t.track(visit)
    t.track({ kind: 'place_view', place_id: 3, origin: 'map' })
    expect(send).not.toHaveBeenCalled()
    vi.advanceTimersByTime(5_000)
    expect(send).toHaveBeenCalledTimes(1)
    expect(send).toHaveBeenCalledWith({ session_id: 's1', events: [visit, { kind: 'place_view', place_id: 3, origin: 'map' }] })
  })

  it('RF-41.7: envía al llegar a 20 eventos, sin esperar', () => {
    const send = okSend()
    const t = createTracker({ send, enabled: true, sessionId: () => null })
    for (let i = 0; i < MAX_BATCH; i++) t.track(visit)
    expect(send).toHaveBeenCalledTimes(1)
    expect(send.mock.calls[0][0].events).toHaveLength(MAX_BATCH)
  })

  it('RF-41.7: flush envía lo pendiente sin esperar el intervalo', () => {
    const send = okSend()
    const t = createTracker({ send, enabled: true, sessionId: () => null, intervalMs: 60_000 })
    for (let i = 0; i < MAX_BATCH + 5; i++) t.track(visit)
    t.flush()
    expect(send.mock.calls.map((c) => c[0].events.length)).toEqual([MAX_BATCH, 5])
  })

  it('RF-41.9: un error al enviar no sale del tracker', async () => {
    const rejected = vi.fn(() => Promise.reject(new Error('500')))
    const thrown = vi.fn(() => {
      throw new Error('sin red')
    })
    for (const send of [rejected, thrown]) {
      const t = createTracker({ send, enabled: true, sessionId: () => null })
      t.track(visit)
      expect(() => t.flush()).not.toThrow()
    }
    await vi.runAllTimersAsync()
  })

  it('no registra nada si está desactivado', () => {
    const send = okSend()
    const t = createTracker({ send, enabled: false, sessionId: () => null })
    t.track(visit)
    t.flush()
    vi.advanceTimersByTime(10_000)
    expect(send).not.toHaveBeenCalled()
  })
})

describe('tabSessionId', () => {
  it('RF-41.5: crea un UUID por pestaña y lo reutiliza', () => {
    const store = new Map<string, string>()
    const storage = { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) }
    const id = tabSessionId(storage)
    expect(id).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
    expect(tabSessionId(storage)).toBe(id)
  })

  it('RF-41.9: sin sessionStorage usa un id en memoria', () => {
    const broken = {
      getItem: () => {
        throw new Error('bloqueado')
      },
      setItem: () => {},
    }
    const id = tabSessionId(broken)
    expect(id).toBeTruthy()
    expect(tabSessionId(broken)).toBe(id)
  })
})
