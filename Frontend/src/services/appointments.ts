import { api } from './api'
import type {
  Appointment,
  AppointmentCreate,
  AppointmentListParams,
  AppointmentStatus,
  AppointmentType,
  AppointmentTypeWrite,
  AppointmentUpdate,
} from '../types/appointment'
import type { Paginated } from '../types/pagination'

export async function listAppointments(
  { page = 1, statuses, types, ordering, patient, dateFrom, dateTo, search }: AppointmentListParams = {},
  signal?: AbortSignal,
): Promise<Paginated<Appointment>> {
  const { data } = await api.get<Paginated<Appointment>>('/appointments/', {
    // axios drops undefined params.
    params: {
      page,
      patient,
      status: statuses?.join(',') || undefined,
      appointment_type: types?.join(',') || undefined,
      ordering,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      search: search?.trim() || undefined,
    },
    signal,
  })
  return data
}

/** Every appointment in an inclusive date range. Follows pagination. */
export async function listAppointmentsInRange(
  dateFrom: string,
  dateTo: string,
  signal?: AbortSignal,
): Promise<Appointment[]> {
  const appointments: Appointment[] = []
  let page = 1
  let hasNext = true
  while (hasNext) {
    const data = await listAppointments(
      { page, dateFrom, dateTo, ordering: 'scheduled_at' },
      signal,
    )
    appointments.push(...data.results)
    hasNext = data.next !== null
    page += 1
  }
  return appointments
}

export async function createAppointment(payload: AppointmentCreate): Promise<Appointment> {
  const { data } = await api.post<Appointment>('/appointments/', payload)
  return data
}

export async function updateAppointment(
  id: number,
  payload: AppointmentUpdate,
): Promise<Appointment> {
  const { data } = await api.patch<Appointment>(`/appointments/${id}/`, payload)
  return data
}

export async function changeAppointmentStatus(
  id: number,
  status: AppointmentStatus,
): Promise<Appointment> {
  const { data } = await api.post<Appointment>(`/appointments/${id}/status/`, { status })
  return data
}

export async function rescheduleAppointment(
  id: number,
  scheduledAt: string,
): Promise<Appointment> {
  const { data } = await api.post<Appointment>(`/appointments/${id}/reschedule/`, {
    scheduled_at: scheduledAt,
  })
  return data
}

/** Follows pagination. Type lists are small. */
export async function listAppointmentTypes(
  includeInactive = false,
  signal?: AbortSignal,
): Promise<AppointmentType[]> {
  const types: AppointmentType[] = []
  let page = 1
  let hasNext = true
  while (hasNext) {
    const { data } = await api.get<Paginated<AppointmentType>>('/appointments/types/', {
      params: { page, include_inactive: includeInactive ? 'true' : undefined },
      signal,
    })
    types.push(...data.results)
    hasNext = data.next !== null
    page += 1
  }
  return types
}

export async function createAppointmentType(
  payload: AppointmentTypeWrite,
): Promise<AppointmentType> {
  const { data } = await api.post<AppointmentType>('/appointments/types/', payload)
  return data
}

export async function updateAppointmentType(
  id: number,
  payload: Partial<AppointmentTypeWrite>,
): Promise<AppointmentType> {
  const { data } = await api.patch<AppointmentType>(`/appointments/types/${id}/`, payload)
  return data
}
