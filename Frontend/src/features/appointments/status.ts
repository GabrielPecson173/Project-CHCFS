import { STATUS_LABELS, type AppointmentStatus } from '../../types/appointment'

export const STATUS_COLORS: Record<AppointmentStatus, string> = {
  scheduled: 'blue',
  confirmed: 'teal',
  completed: 'green',
  missed: 'red',
  cancelled: 'gray',
  rescheduled: 'gray',
}

// Mirrors STATUS_TRANSITIONS in services.py.
export const TRANSITIONS: Partial<Record<AppointmentStatus, readonly AppointmentStatus[]>> = {
  scheduled: ['confirmed', 'completed', 'missed', 'cancelled'],
  confirmed: ['completed', 'missed', 'cancelled'],
}

// Mirrors follow-up rule 2: only these appointments can get a follow-up.
export const FOLLOW_UP_STATUSES: readonly AppointmentStatus[] = ['scheduled', 'confirmed', 'missed']

/** No longer happening. Shown greyed out. */
export const isInactive = (status: AppointmentStatus) =>
  status === 'rescheduled' || status === 'cancelled'

export const INACTIVE_BACKGROUND = 'var(--mantine-color-gray-2)'

export const statusText = (status: AppointmentStatus) =>
  status === 'rescheduled' ? 'Old - moved' : STATUS_LABELS[status]
