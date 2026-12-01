// Mirrors apps/patients/serializers.py.

import type { HealthCenterSummary } from './auth'

export interface Patient {
  id: number
  /** Zero-padded, per health center. Example: "00001". */
  patient_number: string
  full_name: string
  /** ISO date: YYYY-MM-DD. */
  date_of_birth: string
  contact_number: string
  email: string
  is_active: boolean
  health_center: HealthCenterSummary
  created_at: string
  updated_at: string
}

/** Contact number or email is required. Backend enforces. */
export interface PatientWrite {
  full_name: string
  date_of_birth: string
  contact_number?: string
  email?: string
}

export type PatientUpdate = Partial<PatientWrite>

export interface PatientListParams {
  page?: number
  includeInactive?: boolean
  search?: string
}