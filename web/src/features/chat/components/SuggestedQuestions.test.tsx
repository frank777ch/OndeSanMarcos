import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useChatStore } from '../store/useChatStore'
import { SUGGESTIONS } from '../suggestions'
import { SuggestedQuestions } from './SuggestedQuestions'

const send = vi.fn()
const reset = (status: 'idle' | 'sending' = 'idle') =>
  useChatStore.setState({ messages: [], status, error: null, lastQuery: null, send })

const group = () => screen.getByRole('group', { name: 'Preguntas sugeridas' })
const buttons = () => screen.getAllByRole('button')

describe('SuggestedQuestions (HU-06)', () => {
  beforeEach(() => {
    send.mockReset()
    reset()
  })

  it('RF-06.1, 06.2: 3 preguntas de la lista en una grilla de 3 columnas', () => {
    render(<SuggestedQuestions />)
    expect(group().className).toContain('grid-cols-3')
    expect(buttons()).toHaveLength(3)
    for (const b of buttons()) expect(SUGGESTIONS).toContain(b.textContent)
  })

  it('RF-06.3: al tocar una se envía su texto', async () => {
    render(<SuggestedQuestions />)
    const first = buttons()[0]
    await userEvent.click(first)
    expect(send).toHaveBeenCalledWith(first.textContent)
  })

  it('RF-06.7: se envía con el teclado y el área táctil es de 44 px', async () => {
    render(<SuggestedQuestions />)
    await userEvent.tab()
    expect(buttons()[0]).toHaveFocus()
    await userEvent.keyboard('{Enter}')
    expect(send).toHaveBeenCalledWith(buttons()[0].textContent)
    for (const b of buttons()) expect(b.className).toContain('min-h-11')
  })

  it('RF-06.6: mientras se envía no se pueden tocar', async () => {
    reset('sending')
    render(<SuggestedQuestions />)
    for (const b of buttons()) expect(b).toBeDisabled()
    await userEvent.click(buttons()[0])
    expect(send).not.toHaveBeenCalled()
  })

  it('no cambian al volver a pintarse', () => {
    const { rerender } = render(<SuggestedQuestions />)
    const before = buttons().map((b) => b.textContent)
    rerender(<SuggestedQuestions />)
    expect(buttons().map((b) => b.textContent)).toEqual(before)
  })
})
