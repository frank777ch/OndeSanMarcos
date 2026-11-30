import { create } from 'zustand'
import {
  fetchStatsActivity,
  fetchStatsGaps,
  fetchStatsRankings,
  fetchStatsSummary,
  type StatsRange,
} from '@/services/api/adminStatsApi'
import type { BlockState, RangeDays, StatsActivity, StatsGaps, StatsRankings, StatsSummary } from '../types'

interface Blocks {
  summary: BlockState<StatsSummary>
  activity: BlockState<StatsActivity>
  rankings: BlockState<StatsRankings>
  gaps: BlockState<StatsGaps>
}

interface StatsState {
  days: RangeDays
  blocks: Blocks
  /** Cambia el rango y recarga todos los bloques (RF-41.23). */
  setDays: (days: RangeDays) => void
  /** Pide los cuatro bloques en paralelo; cada uno se resuelve por su cuenta (RF-41.29). */
  load: () => void
}

/** Fecha `YYYY-MM-DD` en hora de Lima. */
export function limaDate(date: Date): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima', year: 'numeric', month: '2-digit', day: '2-digit' }).format(date)
}

/** Los últimos `days` días de Lima, hoy incluido. */
export function rangeFor(days: RangeDays, now: Date = new Date()): StatsRange {
  const to = limaDate(now)
  const [y, m, d] = to.split('-').map(Number)
  const from = new Date(Date.UTC(y, m - 1, d - (days - 1))).toISOString().slice(0, 10)
  return { from, to }
}

const loading = (): Blocks => ({
  summary: { status: 'loading' },
  activity: { status: 'loading' },
  rankings: { status: 'loading' },
  gaps: { status: 'loading' },
})

let generation = 0

export const useStatsStore = create<StatsState>((set, get) => ({
  days: 30,
  blocks: loading(),
  setDays: (days) => {
    set({ days })
    get().load()
  },
  load: () => {
    const id = ++generation
    const range = rangeFor(get().days)
    set({ blocks: loading() })
    const run = <K extends keyof Blocks>(key: K, fetcher: (r: StatsRange) => Promise<unknown>) => {
      fetcher(range)
        .then((data) => {
          if (id === generation) set((s) => ({ blocks: { ...s.blocks, [key]: { status: 'ready', data } } }))
        })
        .catch(() => {
          if (id === generation) set((s) => ({ blocks: { ...s.blocks, [key]: { status: 'error' } } }))
        })
    }
    run('summary', fetchStatsSummary)
    run('activity', fetchStatsActivity)
    run('rankings', fetchStatsRankings)
    run('gaps', fetchStatsGaps)
  },
}))
