import { api } from './api'
import type { Paginated } from '../types/pagination'
import type {
  Patient,
  PatientListParams,
  PatientUpdate,
  PatientWrite,
} from '../types/patient'

export async function listPatients(
  { page = 1, includeInactive = false, search = '' }: PatientListParams = {},
  signal?: AbortSignal,
): Promise<Paginated<Patient>> {
  const term = search.trim()
  const { data } = await api.get<Paginated<Patient>>('/patients/', {
    params: {
      page,
      ...(includeInactive ? { include_inactive: 'true' } : {}),
      ...(term ? { search: term } : {}),
    },
    signal,
  })
  return data
}

export async function getPatient(id: number, signal?: AbortSignal): Promise<Patient> {
  const { data } = await api.get<Patient>(`/patients/${id}/`, { signal })
  return data
}

export async function createPatient(payload: PatientWrite): Promise<Patient> {
  const { data } = await api.post<Patient>('/patients/', payload)
  return data
}

export async function updatePatient(id: number, payload: PatientUpdate): Promise<Patient> {
  const { data } = await api.patch<Patient>(`/patients/${id}/`, payload)
  return data
}

/** Soft delete. Backend sets is_active=false. */
export async function deactivatePatient(id: number): Promise<void> {
  await api.delete(`/patients/${id}/`)
}