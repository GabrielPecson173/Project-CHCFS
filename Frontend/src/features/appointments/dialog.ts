import type { Appointment, AppointmentStatus } from '../../types/appointment'

export type Dialog =
  | { kind: 'create'; date?: string }
  | { kind: 'types' }
  | { kind: 'edit'; appointment: Appointment }
  | { kind: 'reschedule'; appointment: Appointment }
  | { kind: 'follow-up'; appointment: Appointment }
  | { kind: 'status'; appointment: Appointment; status: AppointmentStatus }
