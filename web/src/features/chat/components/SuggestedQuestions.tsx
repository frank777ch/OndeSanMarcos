import { useState } from 'react'
import { useChatStore } from '../store/useChatStore'
import { pickSuggestions } from '../suggestions'

/**
 * Preguntas de ejemplo encima de la caja de texto, con el chat vacío (HU-06). Una por columna en
 * todos los anchos (RF-06.2); se eligen al montarse, así que cada chat nuevo trae las suyas.
 */
export function SuggestedQuestions() {
  const send = useChatStore((s) => s.send)
  const sending = useChatStore((s) => s.status === 'sending')
  const [questions] = useState(() => pickSuggestions())

  return (
    <div role="group" aria-label="Preguntas sugeridas" className="mb-2 grid grid-cols-3 gap-2">
      {questions.map((q) => (
        <button
          key={q}
          type="button"
          disabled={sending}
          onClick={() => void send(q)}
          className="min-h-11 min-w-0 rounded-lg border border-border bg-bg px-2 py-2 text-center text-[0.8125rem] leading-snug text-balance shadow-sm [overflow-wrap:anywhere] transition-colors hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:cursor-not-allowed disabled:opacity-60 md:text-sm"
        >
          {q}
        </button>
      ))}
    </div>
  )
}
