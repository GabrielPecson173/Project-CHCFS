// Mirrors apps/patients/serializers.py.

import type { HealthCenterSummary } from './auth'

export type Sex = 'male' | 'female'

export interface Patient {
  id: number
  /** Zero-padded, per health center. Example: "00001". */
  patient_number: string
  /** Read only. Joined from first, middle, last, suffix. */
  full_name: string
  first_name: string
  middle_name: string
  last_name: string
  suffix: string
  /** ISO date: YYYY-MM-DD. */
  date_of_birth: string
  /** Empty string when not recorded. */
  sex: Sex | ''
  contact_number: string
  email: string
  address_line: string
  purok_sitio: string
  barangay: string
  emergency_contact_name: string
  emergency_contact_phone: string
  /** User id of the assigned BHW. Null when unassigned. */
  assigned_bhw: number | null
  is_active: boolean
  /** ISO datetime. Null while active. */
  deactivated_at: string | null
  health_center: HealthCenterSummary
  created_at: string
  updated_at: string
}

/** Contact number or email is required. Backend enforces. */
export interface PatientWrite {
  first_name: string
  last_name: string
  date_of_birth: string
  middle_name?: string
  suffix?: string
  sex?: Sex | ''
  contact_number?: string
  email?: string
  address_line?: string
  purok_sitio?: string
  barangay?: string
  emergency_contact_name?: string
  emergency_contact_phone?: string
  /** Same-center active BHW user id, or null to unassign. */
  assigned_bhw?: number | null
}

export type PatientUpdate = Partial<PatientWrite>

export interface PatientListParams {
  page?: number
  includeInactive?: boolean
  search?: string
}