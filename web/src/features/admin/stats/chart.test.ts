import { cellColor, describeChange, niceScale } from './chart'
import { rangeFor } from './store/useStatsStore'

describe('niceScale', () => {
  it('redondea el máximo del eje a pasos legibles', () => {
    expect(niceScale(0)).toEqual({ top: 4, step: 1 })
    expect(niceScale(87)).toEqual({ top: 100, step: 25 })
    expect(niceScale(9)).toEqual({ top: 10, step: 2.5 })
    expect(niceScale(1234)).toEqual({ top: 1500, step: 500 })
  })
})

describe('RF-41.24: variación frente al periodo anterior', () => {
  it('en conteos, en porcentaje', () => {
    expect(describeChange({ value: 120, previous: 100 })).toEqual({ text: '+20 %', direction: 'up' })
    expect(describeChange({ value: 50, previous: 100 })).toEqual({ text: '−50 %', direction: 'down' })
    expect(describeChange({ value: 5, previous: 5 })).toEqual({ text: 'igual', direction: 'flat' })
  })

  it('sin periodo anterior no hay variación que mostrar', () => {
    expect(describeChange({ value: 5, previous: 0 })).toBeNull()
    expect(describeChange({ value: 0, previous: 0 })).toEqual({ text: 'igual', direction: 'flat' })
  })

  it('en porcentajes, en puntos', () => {
    expect(describeChange({ value: 12.5, previous: 10 }, true)).toEqual({ text: '+2.5 pts', direction: 'up' })
    expect(describeChange({ value: 10, previous: 12 }, true)).toEqual({ text: '−2 pts', direction: 'down' })
  })
})

describe('RF-41.26: color del mapa de calor', () => {
  it('cero es el fondo; más actividad, más color', () => {
    expect(cellColor(0, 10)).toBe('var(--color-surface)')
    expect(cellColor(10, 10)).toContain('100%')
    expect(cellColor(5, 10)).toContain('58%')
  })
})

describe('RF-41.23: rango en días de Lima', () => {
  it('los últimos N días con hoy incluido, en hora de Lima', () => {
    // 1 de diciembre 03:00 UTC = 30 de noviembre 22:00 en Lima.
    const now = new Date('2026-12-01T03:00:00Z')
    expect(rangeFor(7, now)).toEqual({ from: '2026-11-24', to: '2026-11-30' })
    expect(rangeFor(30, now)).toEqual({ from: '2026-11-01', to: '2026-11-30' })
    expect(rangeFor(90, now).from).toBe('2026-09-02')
  })
})
