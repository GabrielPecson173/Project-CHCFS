import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

import {
  createPatient,
  deactivatePatient,
  getPatient,
  getPatientPreferences,
  listPatients,
  updatePatient,
  updatePatientPreferences,
} from '../../services/patients'
import type {
  PatientListParams,
  PatientPreferenceUpdate,
  PatientUpdate,
  PatientWrite,
} from '../../types/patient'

export const patientKeys = {
  all: ['patients'] as const,
  lists: () => [...patientKeys.all, 'list'] as const,
  list: (params: PatientListParams) => [...patientKeys.lists(), params] as const,
  details: () => [...patientKeys.all, 'detail'] as const,
  detail: (id: number) => [...patientKeys.details(), id] as const,
  preferences: (id: number) => [...patientKeys.detail(id), 'preferences'] as const,
}

export function usePatients(params: PatientListParams = {}) {
  return useQuery({
    queryKey: patientKeys.list(params),
    queryFn: ({ signal }) => listPatients(params, signal),
    placeholderData: keepPreviousData,
  })
}

export function usePatient(id: number | undefined) {
  return useQuery({
    queryKey: patientKeys.detail(id ?? 0),
    queryFn: ({ signal }) => getPatient(id as number, signal),
    enabled: id !== undefined,
  })
}

export function useCreatePatient() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: PatientWrite) => createPatient(payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: patientKeys.all }),
  })
}

export function useUpdatePatient(id: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: PatientUpdate) => updatePatient(id, payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: patientKeys.all }),
  })
}

export function useDeactivatePatient() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => deactivatePatient(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: patientKeys.all }),
  })
}

export function usePatientPreferences(id: number) {
  return useQuery({
    queryKey: patientKeys.preferences(id),
    queryFn: ({ signal }) => getPatientPreferences(id, signal),
  })
}

export function useUpdatePatientPreferences(id: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: PatientPreferenceUpdate) => updatePatientPreferences(id, payload),
    onSuccess: (data) => queryClient.setQueryData(patientKeys.preferences(id), data),
  })
}