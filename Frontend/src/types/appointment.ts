// Mirrors apps/appointments/serializers.py.

import type { HealthCenterSummary, Role } from './auth'

export type AppointmentStatus =
  | 'scheduled'
  | 'confirmed'
  | 'completed'
  | 'missed'
  | 'cancelled'
  | 'rescheduled'

export const STATUS_LABELS: Record<AppointmentStatus, string> = {
  scheduled: 'Scheduled',
  confirmed: 'Confirmed',
  completed: 'Completed',
  missed: 'Missed',
  cancelled: 'Cancelled',
  rescheduled: 'Rescheduled',
}

export interface AppointmentType {
  id: number
  name: string
  duration_minutes: number
  instructions: string
  is_active: boolean
  health_center: HealthCenterSummary
  created_at: string
  updated_at: string
}

export interface AppointmentTypeWrite {
  name: string
  duration_minutes?: number
  instructions?: string
  is_active?: boolean
}

export interface Appointment {
  id: number
  patient: { id: number; patient_number: string; full_name: string }
  appointment_type: Pick<
    AppointmentType,
    'id' | 'name' | 'duration_minutes' | 'instructions'
  >
  /** ISO datetime. */
  scheduled_at: string
  status: AppointmentStatus
  status_display: string
  rescheduled_from: number | null
  assigned_staff: { id: number; username: string; full_name: string; role: Role } | null
  notes: string
  health_center: HealthCenterSummary
  created_at: string
  updated_at: string
}

export interface AppointmentCreate {
  patient: number
  appointment_type: number
  scheduled_at: string
  assigned_staff?: number | null
  notes?: string
}

export type AppointmentUpdate = Partial<Omit<AppointmentCreate, 'patient'>>

export type AppointmentOrdering =
  | 'scheduled_at'
  | '-scheduled_at'
  | 'created_at'
  | '-created_at'
  | 'patient'
  | '-patient'

export interface AppointmentListParams {
  page?: number
  statuses?: AppointmentStatus[]
  types?: number[]
  ordering?: AppointmentOrdering
  patient?: number
  /** YYYY-MM-DD */
  dateFrom?: string
  /** YYYY-MM-DD */
  dateTo?: string
  search?: string
}
