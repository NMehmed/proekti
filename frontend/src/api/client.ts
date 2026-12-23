import { messages } from '../messages'

// Dispatched on window when a request finds out that the session has ended.
export const SESSION_EXPIRED_EVENT = 'proekti:session-expired'

export class ApiError extends Error {
  // The HTTP status; 0 when the server could not be reached.
  readonly status: number
  // The message from the server.
  readonly detail: string
  // Validation errors by field name.
  readonly fieldErrors: Record<string, string>

  constructor(
    status: number,
    detail: string,
    fieldErrors: Record<string, string> = {},
  ) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
    this.fieldErrors = fieldErrors
  }
}

interface ErrorItem {
  loc?: unknown
  msg?: string
}

function readCsrfToken(): string | undefined {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]*)/)
  return match ? decodeURIComponent(match[1]) : undefined
}

function toApiError(status: number, data: unknown): ApiError {
  const detail = (data as { detail?: unknown } | null)?.detail
  if (!Array.isArray(detail)) {
    const text = typeof detail === 'string' ? detail : messages.common.unknownError
    return new ApiError(status, text)
  }
  // A list of validation errors, each pointing at the field it is about.
  const texts: string[] = []
  const fieldErrors: Record<string, string> = {}
  for (const item of detail as ErrorItem[]) {
    if (!item.msg) continue
    texts.push(item.msg)
    const field = Array.isArray(item.loc) ? item.loc.at(-1) : undefined
    if (typeof field === 'string') fieldErrors[field] = item.msg
  }
  const text = texts.join(' ') || messages.common.unknownError
  return new ApiError(status, text, fieldErrors)
}

export async function request<T>(
  method: 'GET' | 'POST' | 'PATCH' | 'DELETE',
  url: string,
  body?: unknown,
): Promise<T> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  // Django reads the CSRF token for a session from this header.
  const csrfToken = method === 'GET' ? undefined : readCsrfToken()
  if (csrfToken) headers['X-CSRFToken'] = csrfToken

  let response: Response
  try {
    response = await fetch(url, {
      method,
      credentials: 'include',
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, messages.common.networkError)
  }
  if (response.status === 204) return undefined as T

  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    // A request that finds the session ended signs the user out everywhere;
    // the auth endpoints are left out, because a 401 there is a normal answer.
    if (response.status === 401 && !url.startsWith('/api/auth/')) {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
    }
    throw toApiError(response.status, data)
  }
  return data as T
}

// Sends a form that carries a file; the browser sets the content type for it.
export async function upload<T>(url: string, form: FormData): Promise<T> {
  const csrfToken = readCsrfToken()
  let response: Response
  try {
    response = await fetch(url, {
      method: 'POST',
      credentials: 'include',
      headers: csrfToken ? { 'X-CSRFToken': csrfToken } : {},
      body: form,
    })
  } catch {
    throw new ApiError(0, messages.common.networkError)
  }
  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401) {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
    }
    throw toApiError(response.status, data)
  }
  return data as T
}

// Fetches a file and has the browser offer to save it under its name.
export async function download(url: string, name: string): Promise<void> {
  let response: Response
  try {
    response = await fetch(url, { credentials: 'include' })
  } catch {
    throw new ApiError(0, messages.common.networkError)
  }
  if (!response.ok) {
    const data: unknown = await response.json().catch(() => null)
    if (response.status === 401) {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
    }
    throw toApiError(response.status, data)
  }
  // A link of a moment, pressed once; the browser then saves the file.
  const href = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = href
  link.download = name
  document.body.append(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(href), 1000)
}

// A short Bulgarian message for a failed request.
export function errorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return messages.common.unknownError
  if (error.status === 403) {
    return error.detail === 'CSRF check Failed.'
      ? messages.common.csrfFailed
      : messages.common.forbidden
  }
  if (error.status === 404) return messages.common.notFound
  // The server locks a username after too many wrong passwords.
  if (error.status === 429) return messages.common.tooManyAttempts
  return error.detail
}

// Splits a failed request into a message for the whole form and errors per field.
// Server validation texts stay in their field; the form message is left empty then.
export function describeFailure(error: unknown): {
  message: string
  fieldErrors: Record<string, string>
} {
  if (!(error instanceof ApiError)) {
    return { message: messages.common.unknownError, fieldErrors: {} }
  }
  const onlyFieldErrors = Object.keys(error.fieldErrors).length > 0
  return {
    message: onlyFieldErrors ? '' : errorMessage(error),
    fieldErrors: error.fieldErrors,
  }
}
