// Mirrors apps/accounts/serializers.py (account management). System Admin only.
// No password is ever returned by the API.

import type { HealthCenterSummary, Role } from './auth'

/** system_admin cannot be created, assigned or edited through the API. */
export type ManageableRole = Exclude<Role, 'system_admin'>

export const MANAGEABLE_ROLES: readonly ManageableRole[] = [
  'health_center_admin',
  'nurse_midwife',
  'bhw',
]

export interface Account {
  id: number
  username: string
  email: string
  first_name: string
  last_name: string
  role: Role
  /** null for system admins. */
  health_center: HealthCenterSummary | null
  is_active: boolean
  last_login: string | null
  date_joined: string
}

export interface AccountCreate {
  username: string
  email: string
  first_name: string
  last_name: string
  role: ManageableRole
  /** Must be an active health center. */
  health_center: number
  /** Temporary password. Write-only. */
  password: string
}

/** Username, health center, active status and password are not editable here. */
export type AccountUpdate = Partial<
  Pick<AccountCreate, 'first_name' | 'last_name' | 'email' | 'role'>
>

export interface AccountListParams {
  page?: number
  roles?: Role[]
  healthCenter?: number
  isActive?: boolean
  search?: string
}
