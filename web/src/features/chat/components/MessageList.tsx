import { useRef } from 'react'
import { ArrowDown } from 'lucide-react'
import { IconButton } from '@/components/IconButton/IconButton'
import { useChatStore } from '../store/useChatStore'
import { useStickToBottom } from '../hooks/useStickToBottom'
import { AssistantMessage } from './AssistantMessage'
import { ChatError } from './ChatError'
import { ChatWelcome } from './ChatWelcome'
import { TypingIndicator } from './TypingIndicator'
import { UserMessage } from './UserMessage'

export function MessageList() {
  const messages = useChatStore((s) => s.messages)
  const status = useChatStore((s) => s.status)
  const error = useChatStore((s) => s.error)
  const listRef = useRef<HTMLDivElement>(null)
  const last = messages.at(-1)
  /** Hay una respuesta escribiéndose (HU-43). */
  const writing = last?.role === 'assistant' && last.state === 'streaming'

  // Mi propia pregunta siempre baja al final; una respuesta solo si ya estaba abajo. El largo del
  // último texto cuenta como cambio: la lista sigue a una respuesta que crece (RF-43.7).
  const { away, onScroll, scrollToBottom } = useStickToBottom(
    listRef,
    `${messages.length}:${status}:${last?.text.length ?? 0}`,
    last?.role === 'user',
  )

  return (
    <div className="relative min-h-0 flex-1">
      <div
        ref={listRef}
        role="log"
        aria-live="polite"
        // Mientras se escribe, los lectores de pantalla esperan a que termine para anunciarla (RF-43.8).
        aria-busy={writing}
        aria-label="Conversación"
        onScroll={onScroll}
        className="h-full overflow-y-auto"
      >
        {/* La barra de desplazamiento queda en el borde; el contenido va en una columna de 48 rem. */}
        {/* Mensajes un poco más pequeños en móvil (13,5 px sobre la base del 90 %); 16 px desde md. */}
        <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col gap-6 px-4 py-6 text-[0.9375rem] md:px-6 md:text-base">
          {messages.length === 0 && status === 'idle' && <ChatWelcome />}
          {messages.map((m) =>
            m.role === 'user' ? (
              <UserMessage key={m.id} text={m.text} />
            ) : (
              <AssistantMessage key={m.id} text={m.text} places={m.places} route={m.route} state={m.state} />
            ),
          )}
          {/* «escribiendo…» hasta que llega el primer trozo; desde ahí se ve el mensaje (RF-43.2). */}
          {status === 'sending' && !writing && <TypingIndicator />}
          {status === 'error' && error && <ChatError message={error} />}
        </div>
      </div>
      {away && (
        <IconButton
          label="Ir al último mensaje"
          className="absolute bottom-3 left-1/2 -translate-x-1/2 shadow-md"
          onClick={() => scrollToBottom(true)}
        >
          <ArrowDown size={20} aria-hidden="true" />
        </IconButton>
      )}
    </div>
  )
}
