import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { isAxiosError } from 'axios'

import {
  assignFollowUp,
  closeFollowUp,
  createFollowUp,
  escalateFollowUp,
  getFollowUp,
  listFollowUps,
  logContactAttempt,
  resolveEscalation,
} from '../../services/followUps'
import { listStaff } from '../../services/staff'
import type {
  ClosureReason,
  ContactAttemptCreate,
  FollowUpCreate,
  FollowUpListParams,
} from '../../types/followUp'
import type { StaffListParams } from '../../types/staff'

export const followUpKeys = {
  all: ['follow-ups'] as const,
  list: (params: FollowUpListParams) => [...followUpKeys.all, 'list', params] as const,
  detail: (id: number) => [...followUpKeys.all, 'detail', id] as const,
}

export const staffKeys = {
  all: ['staff'] as const,
  list: (params: StaffListParams) => [...staffKeys.all, 'list', params] as const,
}

export function useFollowUps(params: FollowUpListParams = {}) {
  return useQuery({
    queryKey: followUpKeys.list(params),
    queryFn: ({ signal }) => listFollowUps(params, signal),
    placeholderData: keepPreviousData,
  })
}

export function useFollowUp(id: number, enabled = true) {
  return useQuery({
    queryKey: followUpKeys.detail(id),
    queryFn: ({ signal }) => getFollowUp(id, signal),
    enabled,
    retry: (count, error) =>
      !(isAxiosError(error) && error.response?.status === 404) && count < 2,
  })
}

/** Set `enabled` false for roles that cannot list staff (BHW). */
export function useStaff(params: StaffListParams = {}, enabled = true) {
  return useQuery({
    queryKey: staffKeys.list(params),
    queryFn: ({ signal }) => listStaff(params, signal),
    enabled,
    staleTime: 5 * 60_000,
  })
}

function useFollowUpMutation<TInput, TResult>(
  mutationFn: (input: TInput) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    // Also refetch after errors: another user may have changed the record.
    onSettled: () => queryClient.invalidateQueries({ queryKey: followUpKeys.all }),
  })
}

export const useCreateFollowUp = () =>
  useFollowUpMutation((payload: FollowUpCreate) => createFollowUp(payload))

export const useAssignFollowUp = () =>
  useFollowUpMutation(({ id, assignedTo }: { id: number; assignedTo: number | null }) =>
    assignFollowUp(id, assignedTo),
  )

export const useLogContactAttempt = () =>
  useFollowUpMutation(({ id, payload }: { id: number; payload: ContactAttemptCreate }) =>
    logContactAttempt(id, payload),
  )

export const useCloseFollowUp = () =>
  useFollowUpMutation(({ id, reason }: { id: number; reason: ClosureReason }) =>
    closeFollowUp(id, reason),
  )

export const useEscalateFollowUp = () =>
  useFollowUpMutation(({ id, reason }: { id: number; reason: string }) =>
    escalateFollowUp(id, reason),
  )

export const useResolveEscalation = () =>
  useFollowUpMutation(({ id, resolutionNotes }: { id: number; resolutionNotes?: string }) =>
    resolveEscalation(id, resolutionNotes),
  )
