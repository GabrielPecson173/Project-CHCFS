import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

import {
  changeAppointmentStatus,
  createAppointment,
  createAppointmentType,
  listAppointments,
  listAppointmentsInRange,
  listAppointmentTypes,
  rescheduleAppointment,
  updateAppointment,
  updateAppointmentType,
} from '../../services/appointments'
import type {
  AppointmentCreate,
  AppointmentListParams,
  AppointmentStatus,
  AppointmentTypeWrite,
  AppointmentUpdate,
} from '../../types/appointment'
import { followUpKeys } from '../followUps/queries'

export const appointmentKeys = {
  all: ['appointments'] as const,
  list: (params: AppointmentListParams) =>
    [...appointmentKeys.all, 'list', params] as const,
  types: (includeInactive: boolean) =>
    [...appointmentKeys.all, 'types', includeInactive] as const,
}

export function useAppointments(params: AppointmentListParams = {}) {
  return useQuery({
    queryKey: appointmentKeys.list(params),
    queryFn: ({ signal }) => listAppointments(params, signal),
    placeholderData: keepPreviousData,
  })
}

export function useAppointmentRange(dateFrom: string, dateTo: string) {
  return useQuery({
    queryKey: [...appointmentKeys.all, 'range', dateFrom, dateTo] as const,
    queryFn: ({ signal }) => listAppointmentsInRange(dateFrom, dateTo, signal),
    placeholderData: keepPreviousData,
  })
}

export function useAppointmentTypes(includeInactive = false) {
  return useQuery({
    queryKey: appointmentKeys.types(includeInactive),
    queryFn: ({ signal }) => listAppointmentTypes(includeInactive, signal),
  })
}

function useAppointmentMutation<TInput, TResult>(
  mutationFn: (input: TInput) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    // Also refetch after errors: another user may have changed the record.
    // Follow-ups too: marking missed creates one, and they show appointment status.
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: appointmentKeys.all }),
        queryClient.invalidateQueries({ queryKey: followUpKeys.all }),
      ]),
  })
}

export const useCreateAppointment = () =>
  useAppointmentMutation((payload: AppointmentCreate) => createAppointment(payload))

export const useUpdateAppointment = () =>
  useAppointmentMutation(({ id, payload }: { id: number; payload: AppointmentUpdate }) =>
    updateAppointment(id, payload),
  )

export const useChangeStatus = () =>
  useAppointmentMutation(({ id, status }: { id: number; status: AppointmentStatus }) =>
    changeAppointmentStatus(id, status),
  )

export const useReschedule = () =>
  useAppointmentMutation(({ id, scheduledAt }: { id: number; scheduledAt: string }) =>
    rescheduleAppointment(id, scheduledAt),
  )

export const useSaveAppointmentType = () =>
  useAppointmentMutation(
    ({ id, payload }: { id: number | null; payload: AppointmentTypeWrite }) =>
      id === null ? createAppointmentType(payload) : updateAppointmentType(id, payload),
  )
