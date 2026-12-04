import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

import {
  createAccount,
  deactivateAccount,
  listAccounts,
  reactivateAccount,
  resetAccountPassword,
  updateAccount,
} from '../../services/accounts'
import { listHealthCenters } from '../../services/healthCenters'
import type { AccountCreate, AccountListParams, AccountUpdate } from '../../types/account'
import { staffKeys } from '../followUps/queries'

export const accountKeys = {
  all: ['accounts'] as const,
  list: (params: AccountListParams) => [...accountKeys.all, 'list', params] as const,
}

export const healthCenterKeys = {
  all: ['health-centers'] as const,
  list: () => [...healthCenterKeys.all, 'list'] as const,
}

export function useAccounts(params: AccountListParams = {}) {
  return useQuery({
    queryKey: accountKeys.list(params),
    queryFn: ({ signal }) => listAccounts(params, signal),
    placeholderData: keepPreviousData,
  })
}

/** System Admin only. Set `enabled` false for anyone else. */
export function useHealthCenters(enabled = true) {
  return useQuery({
    queryKey: healthCenterKeys.list(),
    queryFn: ({ signal }) => listHealthCenters(signal),
    enabled,
    staleTime: 5 * 60_000,
  })
}

function useAccountMutation<TInput, TResult>(
  mutationFn: (input: TInput) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    // Also refetch after errors: another admin may have changed the account.
    // Assignee pickers list active staff, so they go stale too.
    onSettled: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: accountKeys.all }),
        queryClient.invalidateQueries({ queryKey: staffKeys.all }),
      ])
    },
  })
}

export const useCreateAccount = () =>
  useAccountMutation((payload: AccountCreate) => createAccount(payload))

export const useUpdateAccount = () =>
  useAccountMutation(({ id, payload }: { id: number; payload: AccountUpdate }) =>
    updateAccount(id, payload),
  )

export const useDeactivateAccount = () =>
  useAccountMutation((id: number) => deactivateAccount(id))

export const useReactivateAccount = () =>
  useAccountMutation((id: number) => reactivateAccount(id))

/** Nothing cached changes on a password reset, so no invalidation. */
export const useResetAccountPassword = () =>
  useMutation({
    mutationFn: ({ id, password }: { id: number; password: string }) =>
      resetAccountPassword(id, password),
  })
