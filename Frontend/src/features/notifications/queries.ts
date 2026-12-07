import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  getAlertSummary,
  listNotifications,
  runNotificationAction,
} from '../../services/notifications'
import type { NotificationAction, NotificationListParams } from '../../types/notification'

const REFRESH_MS = 60_000

export const notificationKeys = {
  all: ['notifications'] as const,
  list: (params: NotificationListParams) => [...notificationKeys.all, 'list', params] as const,
  summary: () => [...notificationKeys.all, 'summary'] as const,
}

export function useNotificationList(params: NotificationListParams) {
  return useQuery({
    queryKey: notificationKeys.list(params),
    queryFn: ({ signal }) => listNotifications(params, signal),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS,
  })
}

export function useAlertSummary() {
  return useQuery({
    queryKey: notificationKeys.summary(),
    queryFn: ({ signal }) => getAlertSummary(signal),
    refetchInterval: REFRESH_MS,
  })
}

export function useNotificationAction() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, action }: { id: number; action: NotificationAction }) =>
      runNotificationAction(id, action),
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationKeys.all }),
  })
}
