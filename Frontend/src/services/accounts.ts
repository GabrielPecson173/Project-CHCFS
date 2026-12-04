import { api } from './api'
import type {
  Account,
  AccountCreate,
  AccountListParams,
  AccountUpdate,
} from '../types/account'
import type { Paginated } from '../types/pagination'

export async function listAccounts(
  { page = 1, roles, healthCenter, isActive, search }: AccountListParams = {},
  signal?: AbortSignal,
): Promise<Paginated<Account>> {
  const term = search?.trim()
  const { data } = await api.get<Paginated<Account>>('/auth/accounts/', {
    // Backend expects comma separated roles and "true" / "false". axios drops undefined params.
    params: {
      page,
      role: roles && roles.length > 0 ? roles.join(',') : undefined,
      health_center: healthCenter,
      is_active: isActive === undefined ? undefined : String(isActive),
      search: term ? term : undefined,
    },
    signal,
  })
  return data
}

export async function createAccount(payload: AccountCreate): Promise<Account> {
  const { data } = await api.post<Account>('/auth/accounts/', payload)
  return data
}

export async function updateAccount(id: number, payload: AccountUpdate): Promise<Account> {
  const { data } = await api.patch<Account>(`/auth/accounts/${id}/`, payload)
  return data
}

export async function deactivateAccount(id: number): Promise<Account> {
  const { data } = await api.post<Account>(`/auth/accounts/${id}/deactivate/`)
  return data
}

export async function reactivateAccount(id: number): Promise<Account> {
  const { data } = await api.post<Account>(`/auth/accounts/${id}/reactivate/`)
  return data
}

/** Responds 204. The password is sent once and never returned. */
export async function resetAccountPassword(id: number, password: string): Promise<void> {
  await api.post(`/auth/accounts/${id}/reset-password/`, { password })
}
