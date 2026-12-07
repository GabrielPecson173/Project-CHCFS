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
