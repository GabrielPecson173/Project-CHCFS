import { api } from './api'
import type { Paginated } from '../types/pagination'
import type {
  AlertSummary,
  InboundMessage,
  InboundMessageDetail,
  InboxListParams,
  ManualMessageWrite,
  MessageTemplate,
  NotificationAction,
  NotificationFeedItem,
  NotificationListParams,
  OutboundNotification,
  NotificationSettings,
  NotificationSettingsUpdate,
  SettingsScope,
  TemplateKey,
  TemplateWrite,
} from '../types/notification'

const scopeParams = (scope: SettingsScope) => ({ health_center: scope ?? undefined })

const templatePath = ({ kind, channel, language }: TemplateKey) =>
  `/notifications/templates/${kind}/${channel}/${language}/`

export async function getNotificationSettings(
  scope: SettingsScope,
  signal?: AbortSignal,
): Promise<NotificationSettings> {
  const { data } = await api.get<NotificationSettings>('/notifications/settings/', {
    params: scopeParams(scope),
    signal,
  })
  return data
}

export async function updateNotificationSettings(
  scope: SettingsScope,
  payload: NotificationSettingsUpdate,
): Promise<NotificationSettings> {
  const { data } = await api.patch<NotificationSettings>('/notifications/settings/', payload, {
    params: scopeParams(scope),
  })
  return data
}

export async function revertNotificationSettings(
  scope: SettingsScope,
): Promise<NotificationSettings> {
  const { data } = await api.delete<NotificationSettings>('/notifications/settings/', {
    params: scopeParams(scope),
  })
  return data
}

export async function listTemplates(
  scope: SettingsScope,
  signal?: AbortSignal,
): Promise<MessageTemplate[]> {
  const { data } = await api.get<MessageTemplate[]>('/notifications/templates/', {
    params: scopeParams(scope),
    signal,
  })
  return data
}

export async function saveTemplate(
  scope: SettingsScope,
  key: TemplateKey,
  payload: TemplateWrite,
): Promise<MessageTemplate> {
  const { data } = await api.put<MessageTemplate>(templatePath(key), payload, {
    params: scopeParams(scope),
  })
  return data
}

export async function revertTemplate(
  scope: SettingsScope,
  key: TemplateKey,
): Promise<MessageTemplate> {
  const { data } = await api.delete<MessageTemplate>(templatePath(key), {
    params: scopeParams(scope),
  })
  return data
}

export async function listNotifications(
  params: NotificationListParams,
  signal?: AbortSignal,
): Promise<Paginated<OutboundNotification>> {
  const { data } = await api.get<Paginated<OutboundNotification>>('/notifications/', {
    params,
    signal,
  })
  return data
}

export async function getNotificationFeed(
  signal?: AbortSignal,
): Promise<Paginated<NotificationFeedItem>> {
  const { data } = await api.get<Paginated<NotificationFeedItem>>('/notifications/feed/', {
    signal,
  })
  return data
}

export async function markNotificationRead(id: number): Promise<void> {
  await api.post(`/notifications/${id}/read/`)
}

export async function markAllNotificationsRead(): Promise<void> {
  await api.post('/notifications/read-all/')
}

export async function getAlertSummary(signal?: AbortSignal): Promise<AlertSummary> {
  const { data } = await api.get<AlertSummary>('/notifications/summary/', { signal })
  return data
}

export async function runNotificationAction(
  id: number,
  action: NotificationAction,
): Promise<OutboundNotification> {
  const { data } = await api.post<OutboundNotification>(`/notifications/${id}/${action}/`)
  return data
}

export async function sendManualMessage(
  payload: ManualMessageWrite,
): Promise<OutboundNotification> {
  const { data } = await api.post<OutboundNotification>('/notifications/manual/', payload)
  return data
}

export async function listInbox(
  params: InboxListParams,
  signal?: AbortSignal,
): Promise<Paginated<InboundMessage>> {
  const { data } = await api.get<Paginated<InboundMessage>>('/notifications/inbox/', {
    params,
    signal,
  })
  return data
}

export async function getInboxMessage(
  id: number,
  signal?: AbortSignal,
): Promise<InboundMessageDetail> {
  const { data } = await api.get<InboundMessageDetail>(`/notifications/inbox/${id}/`, { signal })
  return data
}

export async function markInboxRead(id: number): Promise<InboundMessageDetail> {
  const { data } = await api.post<InboundMessageDetail>(`/notifications/inbox/${id}/read/`)
  return data
}

export async function replyToInboxMessage(
  id: number,
  body: string,
): Promise<InboundMessageDetail> {
  const { data } = await api.post<InboundMessageDetail>(`/notifications/inbox/${id}/reply/`, {
    body,
  })
  return data
}
