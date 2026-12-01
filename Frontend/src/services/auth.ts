import { api } from './api'
import { isUnauthenticated } from '../utils/errors'
import type { Credentials, User } from '../types/auth'

async function ensureCsrfCookie(): Promise<void> {
  await api.get('/auth/csrf/')
}

/** Returns null when there is no active session. */
export async function getCurrentUser(): Promise<User | null> {
  try {
    const { data } = await api.get<User>('/auth/me/')
    // Guards against an HTML page or an unexpected response shape.
    if (typeof data?.username !== 'string') {
      throw new Error('Unexpected response from /auth/me/')
    }
    return data
  } catch (error) {
    if (isUnauthenticated(error)) return null
    throw error
  }
}

export async function loginRequest(credentials: Credentials): Promise<User> {
  await ensureCsrfCookie()
  const { data } = await api.post<User>('/auth/login/', credentials)
  return data
}

export async function logoutRequest(): Promise<void> {
  try {
    await ensureCsrfCookie()
    await api.post('/auth/logout/')
  } catch (error) {
    // An expired session counts as logged out. Anything else is a real failure.
    if (isUnauthenticated(error) && (await getCurrentUser()) === null) return
    throw error
  }
}
