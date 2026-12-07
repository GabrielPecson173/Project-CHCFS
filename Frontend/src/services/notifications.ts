import { api } from './api'
import type { Paginated } from '../types/pagination'
import type {
  AlertSummary,
  MessageTemplate,
  NotificationAction,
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
