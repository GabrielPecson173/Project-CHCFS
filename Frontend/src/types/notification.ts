// Mirrors apps/notifications/serializers.py.

import type { MessageLanguage, PreferredChannel } from './patient'

export type TemplateKind = 'booking_notice' | 'first_reminder' | 'second_reminder'
export type SettingSource = 'center' | 'global' | 'default'

export const KIND_LABELS: Record<TemplateKind, string> = {
  booking_notice: 'Booking notice',
  first_reminder: 'First reminder',
  second_reminder: 'Second reminder',
}

export const SOURCE_LABELS: Record<SettingSource, string> = {
  center: 'Center override',
  global: 'Global',
  default: 'Built-in',
}

/** Must match PLACEHOLDERS in Backend rendering.py. */
export const PLACEHOLDERS = [
  'patient_name',
  'first_name',
  'appointment_type',
  'date',
  'time',
  'health_center',
  'center_contact',
  'instructions',
] as const

export const SUBJECT_MAX_LENGTH = 150
export const BODY_MAX_LENGTH = 1000
export const REMINDER_MAX_HOURS = 168

export interface NotificationSettings {
  booking_notice_enabled: boolean
  first_reminder_enabled: boolean
  first_reminder_hours: number
  second_reminder_enabled: boolean
  second_reminder_hours: number
  /** HH:MM or HH:MM:SS, local time. */
  send_window_start: string
  send_window_end: string
  updated_at: string | null
  source: SettingSource
}

export type NotificationSettingsUpdate = Omit<NotificationSettings, 'updated_at' | 'source'>

export interface TemplateKey {
  kind: TemplateKind
  channel: PreferredChannel
  language: MessageLanguage
}

export interface MessageTemplate extends TemplateKey {
  /** Empty for SMS. */
  subject: string
  body: string
  source: SettingSource
  updated_at: string | null
}

export interface TemplateWrite {
  subject: string
  body: string
}

/** null: global for System Admin, own center for Health Center Admin. */
export type SettingsScope = number | null

export type NotificationStatus =
  | 'queued'
  | 'sending'
  | 'sent'
  | 'delivered'
  | 'failed'
  | 'cancelled'

export const STATUS_LABELS: Record<NotificationStatus, string> = {
  queued: 'Queued',
  sending: 'Sending',
  sent: 'Sent',
  delivered: 'Delivered',
  failed: 'Failed',
  cancelled: 'Cancelled',
}

export interface OutboundNotification {
  id: number
  patient: number
  recipient_name: string
  recipient: string
  health_center_name: string
  kind: TemplateKind
  channel: PreferredChannel
  subject: string
  body: string
  status: NotificationStatus
  attempts: number
  next_attempt_at: string
  last_error: string
  sent_at: string | null
  delivered_at: string | null
  failed_at: string | null
  created_at: string
}

export interface NotificationListParams {
  page?: number
  status?: NotificationStatus
  channel?: PreferredChannel
  search?: string
}

export type NotificationAction = 'retry' | 'cancel'

export interface AlertSummary {
  failed_notifications: number
  overdue_follow_ups: number
  escalated_follow_ups: number
}
