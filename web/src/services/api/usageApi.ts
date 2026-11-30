import { Config } from '@/config'
import type { UsageEvent } from '@/lib/usage/track'

export interface UsageBatch {
  session_id: string | null
  events: UsageEvent[]
}

/**
 * `POST /api/usage` (HU-41). `keepalive` deja terminar el envío aunque la página se cierre.
 * No usa `apiClient`: aquí un error no se muestra ni se registra, solo se descarta (RF-41.9).
 */
export async function sendUsage(batch: UsageBatch): Promise<void> {
  await fetch(`${Config.api.baseUrl}/api/usage`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(batch),
    keepalive: true,
  })
}
