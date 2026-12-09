// Mirrors apps/notifications/serializers.py.

import type { MessageLanguage, PreferredChannel } from './patient'

export type TemplateKind = 'booking_notice' | 'first_reminder' | 'second_reminder'
export type SettingSource = 'center' | 'global' | 'default'

/** Every kind a sent message can have. Only TemplateKind has editable wording. */
export type NotificationKind = TemplateKind | 'reply' | 'manual'

export const KIND_LABELS: Record<NotificationKind, string> = {
  booking_notice: 'Booking notice',
  first_reminder: 'First reminder',
  second_reminder: 'Second reminder',
  reply: 'Staff reply',
  manual: 'Manual message',
}

/** Kinds the scheduler makes. Only these can be retried. */
export const RETRYABLE_KINDS: readonly NotificationKind[] = [
  'booking_notice',
  'first_reminder',
  'second_reminder',
]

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
/** Must match REPLY_MAX_LENGTH in Backend inbox.py. */
export const REPLY_MAX_LENGTH = 320
/** Must match SMS_MAX_LENGTH and OVERRIDE_REASON_MAX_LENGTH in Backend manual.py. */
export const SMS_MAX_LENGTH = 320
export const OVERRIDE_REASON_MAX_LENGTH = 255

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
  /** Staff user who sent a manual message or reply. Empty otherwise. */
  sent_by_name: string
  urgent_override: boolean
  override_reason: string
  kind: NotificationKind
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

export interface NotificationFeedItem extends OutboundNotification {
  /** Per user. Items older than 7 days count as read. */
  is_read: boolean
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
  unread_messages: number
  unread_notifications: number
}

export interface InboundMessage {
  id: number
  /** null: sender matches no single patient. */
  patient: number | null
  patient_name: string
  health_center_name: string
  phone: string
  body: string
  received_at: string
  is_opt_out: boolean
  is_read: boolean
  can_reply: boolean
}

export interface InboundMessageDetail extends InboundMessage {
  replies: OutboundNotification[]
}

export interface ManualMessageWrite {
  patient: number
  channel: PreferredChannel
  /** Email only. */
  subject?: string
  body: string
  /** Send outside the send window. Needs reason. */
  urgent?: boolean
  reason?: string
}

export interface InboxListParams {
  page?: number
  unread?: boolean
  search?: string
}
