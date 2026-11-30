import { Config } from '@/config'

export type ApiErrorKind = 'network' | 'timeout' | 'http' | 'invalid'

const GENERIC_MESSAGE = 'El asistente tuvo un problema. Inténtalo de nuevo.'

/** Texto pensado para el usuario: sin estados, direcciones ni jerga (RF-04.12). */
export function userMessageFor(kind: ApiErrorKind, status?: number): string {
  if (kind === 'network') {
    return 'No pudimos conectarnos con el asistente. Revisa tu conexión e inténtalo de nuevo.'
  }
  if (kind === 'timeout') return 'El asistente tardó demasiado en responder. Inténtalo de nuevo.'
  if (kind === 'http' && status === 503) {
    return 'El asistente no está disponible por ahora. Inténtalo en unos minutos.'
  }
  if (kind === 'http' && status === 422) {
    return 'Tu pregunta no es válida. Escríbela con entre 1 y 1000 caracteres.'
  }
  return GENERIC_MESSAGE
}

/**
 * Error del cliente. `message` es para mostrar al usuario; `detail` es técnico
 * y solo se escribe en la consola (RF-04.24): la interfaz no debe mostrarlo.
 */
export class ApiError extends Error {
  readonly kind: ApiErrorKind
  readonly status?: number
  readonly detail: string
  /** Segundos de espera que indica el servidor (`Retry-After`), p. ej. en un 429. */
  readonly retryAfterSeconds?: number
  /** JSON de la respuesta de error, si el servidor lo envió (p. ej. el `detail` de un 422). */
  readonly body?: unknown

  constructor(kind: ApiErrorKind, detail: string, status?: number, retryAfterSeconds?: number, body?: unknown) {
    super(userMessageFor(kind, status))
    this.name = 'ApiError'
    this.kind = kind
    this.status = status
    this.detail = detail
    this.retryAfterSeconds = retryAfterSeconds
    this.body = body
  }
}

function log(...args: unknown[]): void {
  if (Config.dev.enableLogs) console.log('[api]', ...args)
}

function logFailure(error: ApiError): void {
  if (Config.dev.enableLogs) console.warn('[api]', error.kind, error.detail)
}

interface RequestOptions {
  body?: unknown
  /** Cuerpo `multipart/form-data` (subida de archivos). El navegador fija el `Content-Type` con su frontera. */
  form?: FormData
  /** Cabeceras extra (p. ej. `Authorization`). Solo las añade `adminClient`. */
  headers?: Record<string, string>
  /** Pide al servidor revalidar aunque el navegador tenga una copia vigente (`Cache-Control: no-cache`). */
  fresh?: boolean
  /** Cancela la petición desde fuera (p. ej. una búsqueda que ya no hace falta). */
  signal?: AbortSignal
}

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE'
const SENDS_BODY: Method[] = ['POST', 'PUT']

function parseRetryAfter(response: Response): number | undefined {
  const seconds = Number(response.headers.get('Retry-After'))
  return Number.isFinite(seconds) && seconds > 0 ? seconds : undefined
}

async function request<T>(method: Method, endpoint: string, options: RequestOptions = {}): Promise<T> {
  const url = `${Config.api.baseUrl}${endpoint}`
  const started = performance.now()
  const elapsed = () => `${Math.round(performance.now() - started)}ms`

  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), Config.api.timeoutMs)
  // Si quien llama cancela, se cancela también la petición (sin contarlo como «tiempo agotado»).
  let cancelledByCaller = false
  const onCallerAbort = () => {
    cancelledByCaller = true
    controller.abort()
  }
  if (options.signal?.aborted) onCallerAbort()
  else options.signal?.addEventListener('abort', onCallerAbort, { once: true })

  try {
    let response: Response
    try {
      response = await fetch(url, {
        method,
        headers: {
          ...(SENDS_BODY.includes(method) && !options.form ? { 'Content-Type': 'application/json' } : {}),
          ...options.headers,
        },
        body: options.form ?? (SENDS_BODY.includes(method) ? JSON.stringify(options.body) : undefined),
        cache: options.fresh ? 'no-cache' : undefined,
        signal: controller.signal,
      })
    } catch (cause) {
      // Solo el temporizador cancela la petición: si la señal se abortó, fue el tiempo máximo.
      const aborted = controller.signal.aborted && !cancelledByCaller
      throw new ApiError(
        aborted ? 'timeout' : 'network',
        `${method} ${url}: ${aborted ? `sin respuesta tras ${Config.api.timeoutMs}ms` : String(cause)}`,
      )
    }

    log(method, url, response.status, elapsed())
    if (!response.ok) {
      throw new ApiError(
        'http',
        `${method} ${url}: ${response.status} ${response.statusText}`,
        response.status,
        parseRetryAfter(response),
        await response.json().catch(() => undefined),
      )
    }

    // Sin cuerpo (p. ej. un 204 al borrar): no hay nada que leer.
    if (response.status === 204) return undefined as T

    try {
      return (await response.json()) as T
    } catch (cause) {
      throw new ApiError('invalid', `${method} ${url}: la respuesta no es JSON (${String(cause)})`)
    }
  } catch (error) {
    if (error instanceof ApiError) {
      log(method, url, error.kind, elapsed())
      logFailure(error)
    }
    throw error
  } finally {
    clearTimeout(timer)
    options.signal?.removeEventListener('abort', onCallerAbort)
  }
}

/**
 * `POST` cuya respuesta llega por partes, una línea JSON por evento (NDJSON, HU-43). Llama a
 * `onLine` con cada línea ya parseada, en orden, y termina cuando el servidor cierra el flujo.
 *
 * Los errores son los mismos `ApiError` que `request`: HTTP antes de empezar, red, o `timeout` si
 * pasan `idleMs` sin recibir nada. El tiempo cuenta desde el último trozo, no desde el principio:
 * una respuesta larga que sigue llegando no se corta (RF-43.12).
 */
async function postStream(
  endpoint: string,
  body: unknown,
  onLine: (value: unknown) => void,
  { idleMs = Config.api.timeoutMs }: { idleMs?: number } = {},
): Promise<void> {
  const url = `${Config.api.baseUrl}${endpoint}`
  const started = performance.now()
  const controller = new AbortController()
  let timer: ReturnType<typeof setTimeout> | undefined
  const armIdle = () => {
    clearTimeout(timer)
    timer = setTimeout(() => controller.abort(), idleMs)
  }
  const failure = (cause: unknown) =>
    controller.signal.aborted
      ? new ApiError('timeout', `POST ${url}: sin datos tras ${idleMs}ms`)
      : new ApiError('network', `POST ${url}: ${String(cause)}`)

  armIdle()
  try {
    let response: Response
    try {
      response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal: controller.signal,
      })
    } catch (cause) {
      throw failure(cause)
    }

    log('POST', url, response.status, `${Math.round(performance.now() - started)}ms`)
    if (!response.ok) {
      throw new ApiError(
        'http',
        `POST ${url}: ${response.status} ${response.statusText}`,
        response.status,
        parseRetryAfter(response),
        await response.json().catch(() => undefined),
      )
    }
    if (!response.body) throw new ApiError('invalid', `POST ${url}: la respuesta no trae cuerpo`)

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let pending = ''
    const emit = (line: string) => {
      if (!line.trim()) return
      let value: unknown
      try {
        value = JSON.parse(line)
      } catch (cause) {
        throw new ApiError('invalid', `POST ${url}: línea que no es JSON (${String(cause)})`)
      }
      onLine(value)
    }

    for (;;) {
      let chunk: ReadableStreamReadResult<Uint8Array>
      try {
        chunk = await reader.read()
      } catch (cause) {
        throw failure(cause)
      }
      if (chunk.done) break
      armIdle()
      pending += decoder.decode(chunk.value, { stream: true })
      const lines = pending.split('\n')
      pending = lines.pop() ?? ''
      lines.forEach(emit)
    }
    emit(pending + decoder.decode())
  } catch (error) {
    if (error instanceof ApiError) logFailure(error)
    throw error
  } finally {
    clearTimeout(timer)
    // Si se dejó de leer antes del final (error o `onLine` que lanzó), se libera la conexión.
    controller.abort()
  }
}

export const apiClient = {
  postStream,
  post: <T>(endpoint: string, body: unknown, headers?: Record<string, string>) =>
    request<T>('POST', endpoint, { body, headers }),
  put: <T>(endpoint: string, body: unknown, headers?: Record<string, string>) =>
    request<T>('PUT', endpoint, { body, headers }),
  postForm: <T>(endpoint: string, form: FormData, headers?: Record<string, string>) =>
    request<T>('POST', endpoint, { form, headers }),
  delete: <T>(endpoint: string, headers?: Record<string, string>) =>
    request<T>('DELETE', endpoint, { headers }),
  get: <T>(endpoint: string, headers?: Record<string, string>, options?: { fresh?: boolean; signal?: AbortSignal }) =>
    request<T>('GET', endpoint, { headers, fresh: options?.fresh, signal: options?.signal }),
}
