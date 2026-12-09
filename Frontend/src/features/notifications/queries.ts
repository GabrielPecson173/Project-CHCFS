import { keepPreviousData, skipToken, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  getAlertSummary,
  getInboxMessage,
  getNotificationFeed,
  listInbox,
  listNotifications,
  markAllNotificationsRead,
  markInboxRead,
  markNotificationRead,
  replyToInboxMessage,
  runNotificationAction,
  sendManualMessage,
} from '../../services/notifications'
import type {
  InboxListParams,
  ManualMessageWrite,
  NotificationAction,
  NotificationListParams,
} from '../../types/notification'

const REFRESH_MS = 60_000

export const notificationKeys = {
  all: ['notifications'] as const,
  list: (params: NotificationListParams) => [...notificationKeys.all, 'list', params] as const,
  feed: () => [...notificationKeys.all, 'feed'] as const,
  summary: () => [...notificationKeys.all, 'summary'] as const,
  inbox: (params: InboxListParams) => [...notificationKeys.all, 'inbox', params] as const,
  message: (id: number | null) => [...notificationKeys.all, 'message', id] as const,
}

export function useNotificationList(params: NotificationListParams) {
  return useQuery({
    queryKey: notificationKeys.list(params),
    queryFn: ({ signal }) => listNotifications(params, signal),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS,
  })
}

export function useNotificationFeed(enabled: boolean) {
  return useQuery({
    queryKey: notificationKeys.feed(),
    queryFn: ({ signal }) => getNotificationFeed(signal),
    enabled,
    refetchInterval: REFRESH_MS,
  })
}

export function useMarkNotificationRead() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: markNotificationRead,
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationKeys.all }),
  })
}

export function useMarkAllNotificationsRead() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: markAllNotificationsRead,
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationKeys.all }),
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

export function useSendManualMessage() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: ManualMessageWrite) => sendManualMessage(payload),
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationKeys.all }),
  })
}

export function useInbox(params: InboxListParams, enabled = true) {
  return useQuery({
    enabled,
    queryKey: notificationKeys.inbox(params),
    queryFn: ({ signal }) => listInbox(params, signal),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS,
  })
}

export function useInboxMessage(id: number | null) {
  return useQuery({
    queryKey: notificationKeys.message(id),
    queryFn: id === null ? skipToken : ({ signal }) => getInboxMessage(id, signal),
    refetchInterval: REFRESH_MS,
  })
}

export function useMarkInboxRead() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: markInboxRead,
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationKeys.all }),
  })
}

export function useInboxReply() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: string }) => replyToInboxMessage(id, body),
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationKeys.all }),
  })
}
