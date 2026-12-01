import { isAxiosError } from 'axios'

export function isUnauthenticated(error: unknown): boolean {
  // DRF SessionAuthentication answers 403, not 401, when there is no session.
  return isAxiosError(error) && [401, 403].includes(error.response?.status ?? 0)
}

export function getErrorMessage(error: unknown): string {
  if (!isAxiosError(error)) return 'Something went wrong.'
  if (!error.response) return 'Cannot reach the server.'

  const { status, data } = error.response
  if (status >= 500) return `Server error (${status}).`

  // DRF shapes: { detail: "..." } or { field: ["..."] }
  if (data && typeof data === 'object') {
    for (const [field, value] of Object.entries(data)) {
      const message: unknown = Array.isArray(value) ? value[0] : value
      if (typeof message !== 'string') continue
      return ['detail', 'non_field_errors'].includes(field)
        ? message
        : `${field}: ${message}`
    }
  }
  return `Request failed (${status}).`
}

/** Per-field messages from a DRF 400 response. Empty if none. */
export function getFieldErrors(error: unknown): Record<string, string> {
  if (!isAxiosError(error) || error.response?.status !== 400) return {}
  const data: unknown = error.response.data
  if (!data || typeof data !== 'object' || Array.isArray(data)) return {}

  const result: Record<string, string> = {}
  for (const [field, value] of Object.entries(data)) {
    const message: unknown = Array.isArray(value) ? value[0] : value
    if (typeof message === 'string') result[field] = message
  }
  return result
}