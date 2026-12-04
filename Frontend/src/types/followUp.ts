// Mirrors apps/follow_ups/serializers.py.

import type { AppointmentStatus } from './appointment'
import type { HealthCenterSummary, Role } from './auth'

export type ContactChannel = 'sms' | 'call'

export const CHANNEL_LABELS: Record<ContactChannel, string> = {
  sms: 'SMS',
  call: 'Call',
}

export type ContactOutcome =
  | 'reached'
  | 'no_answer'
  | 'unreachable'
  | 'wrong_number'
  | 'sms_sent_no_reply'

export const OUTCOME_LABELS: Record<ContactOutcome, string> = {
  reached: 'Reached',
  no_answer: 'No answer',
  unreachable: 'Unreachable',
  wrong_number: 'Wrong number',
  sms_sent_no_reply: 'SMS sent, no reply',
}

export type ClosureReason = 'reached' | 'rescheduled' | 'completed' | 'cancelled' | 'other'

export const CLOSURE_REASON_LABELS: Record<ClosureReason, string> = {
  reached: 'Patient reached',
  rescheduled: 'Rescheduled',
  completed: 'Appointment completed',
  cancelled: 'Appointment cancelled',
  other: 'Other',
}

/** Business rule 3: at most 3 attempts per follow-up. */
export const MAX_CONTACT_ATTEMPTS = 3

export interface StaffSummary {
  id: number
  username: string
  full_name: string
  role: Role
}

export interface ContactAttempt {
  id: number
  attempt_number: number
  /** ISO datetime. */
  attempted_at: string
  channel: ContactChannel
  outcome: ContactOutcome
  is_successful: boolean
  staff: StaffSummary | null
  notes: string
  created_at: string
}

export interface Escalation {
  id: number
  flagged_at: string
  flagged_by: StaffSummary | null
  reason: string
  resolved_at: string | null
  resolved_by: StaffSummary | null
  resolution_notes: string
}

export interface FollowUp {
  id: number
  appointment: {
    id: number
    scheduled_at: string
    status: AppointmentStatus
    status_display: string
    appointment_type: { id: number; name: string }
  }
  patient: { id: number; patient_number: string; full_name: string }
  health_center: HealthCenterSummary
  assigned_to: StaffSummary | null
  is_open: boolean
  is_overdue: boolean
  has_active_escalation: boolean
  attempt_count: number
  contact_attempts: ContactAttempt[]
  escalations: Escalation[]
  closed_at: string | null
  closed_by: StaffSummary | null
  /** Empty string while open. */
  closure_reason: ClosureReason | ''
  created_at: string
  updated_at: string
}

export interface FollowUpListParams {
  page?: number
  isOpen?: boolean
  overdue?: boolean
  escalated?: boolean
  assignedTo?: number
  patient?: number
}

export interface FollowUpCreate {
  appointment: number
  assigned_to?: number | null
}

export interface ContactAttemptCreate {
  channel: ContactChannel
  outcome: ContactOutcome
  /** ISO datetime. Server defaults to now. */
  attempted_at?: string
  notes?: string
}
