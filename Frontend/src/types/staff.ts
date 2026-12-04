// Mirrors StaffSerializer in apps/accounts/serializers.py.

import type { HealthCenterSummary, Role } from './auth'

export interface StaffMember {
  id: number
  username: string
  full_name: string
  role: Role
  health_center: HealthCenterSummary | null
}

export interface StaffListParams {
  roles?: Role[]
  search?: string
}
