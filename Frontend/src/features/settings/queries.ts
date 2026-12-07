import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  getNotificationSettings,
  listTemplates,
  revertNotificationSettings,
  revertTemplate,
  saveTemplate,
  updateNotificationSettings,
} from '../../services/notifications'
import type {
  NotificationSettingsUpdate,
  SettingsScope,
  TemplateKey,
  TemplateWrite,
} from '../../types/notification'

export const settingsKeys = {
  all: ['notification-settings'] as const,
  schedule: (scope: SettingsScope) => [...settingsKeys.all, 'schedule', scope] as const,
  templates: (scope: SettingsScope) => [...settingsKeys.all, 'templates', scope] as const,
}

export function useNotificationSettings(scope: SettingsScope) {
  return useQuery({
    queryKey: settingsKeys.schedule(scope),
    queryFn: ({ signal }) => getNotificationSettings(scope, signal),
  })
}

export function useTemplates(scope: SettingsScope) {
  return useQuery({
    queryKey: settingsKeys.templates(scope),
    queryFn: ({ signal }) => listTemplates(scope, signal),
  })
}

// Global changes flow into center views, so invalidate every scope.
function useSettingsMutation<TInput, TResult>(mutationFn: (input: TInput) => Promise<TResult>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: settingsKeys.all }),
  })
}

export function useSaveNotificationSettings(scope: SettingsScope) {
  return useSettingsMutation((payload: NotificationSettingsUpdate) =>
    updateNotificationSettings(scope, payload),
  )
}

export function useRevertNotificationSettings(scope: SettingsScope) {
  return useSettingsMutation(() => revertNotificationSettings(scope))
}

export function useSaveTemplate(scope: SettingsScope, key: TemplateKey) {
  return useSettingsMutation((payload: TemplateWrite) => saveTemplate(scope, key, payload))
}

export function useRevertTemplate(scope: SettingsScope, key: TemplateKey) {
  return useSettingsMutation(() => revertTemplate(scope, key))
}
