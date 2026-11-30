import { pickSuggestions, SUGGESTION_COUNT, SUGGESTIONS } from './suggestions'

describe('preguntas sugeridas (HU-06)', () => {
  it('RF-06.5: 9 preguntas cortas y sin repetir', () => {
    expect(SUGGESTIONS).toHaveLength(9)
    expect(new Set(SUGGESTIONS).size).toBe(SUGGESTIONS.length)
    for (const q of SUGGESTIONS) expect(q.length).toBeLessThanOrEqual(30)
  })

  it('RF-06.5: elige 3 distintas de la lista', () => {
    for (let i = 0; i < 20; i++) {
      const picked = pickSuggestions()
      expect(picked).toHaveLength(SUGGESTION_COUNT)
      expect(new Set(picked).size).toBe(SUGGESTION_COUNT)
      for (const q of picked) expect(SUGGESTIONS).toContain(q)
    }
  })

  it('con un azar fijo el resultado es determinista', () => {
    expect(pickSuggestions(['a', 'b', 'c', 'd'], 3, () => 0)).toEqual(['a', 'b', 'c'])
    expect(pickSuggestions(['a', 'b', 'c', 'd'], 3, () => 0.99)).toEqual(['d', 'a', 'b'])
  })

  it('no pide más de las que hay', () => {
    expect(pickSuggestions(['a', 'b'], 3)).toHaveLength(2)
  })
})
