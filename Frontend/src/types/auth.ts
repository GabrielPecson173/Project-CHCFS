// Mirrors apps/accounts/serializers.py.

export type Role = 'system_admin' | 'health_center_admin' | 'nurse_midwife' | 'bhw'

export const ROLE_LABELS: Record<Role, string> = {
  system_admin: 'System Admin',
  health_center_admin: 'Health Center Admin',
  nurse_midwife: 'Nurse / Midwife',
  bhw: 'Barangay Health Worker',
}

export interface HealthCenterSummary {
  id: number
  name: string
}

export interface User {
  id: number
  username: string
  email: string
  first_name: string
  last_name: string
  role: Role
  /** null for system admins without a center. */
  health_center: HealthCenterSummary | null
}

export interface Credentials {
  /** Username or email. */
  identifier: string
  password: string
}
