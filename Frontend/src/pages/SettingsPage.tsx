import { Alert, Loader, Select, Stack, Title } from '@mantine/core'
import { useState } from 'react'

import { useHealthCenters } from '../features/accounts/queries'
import { selectUser } from '../features/auth/authSlice'
import { useNotificationSettings, useTemplates } from '../features/settings/queries'
import { ScheduleForm } from '../features/settings/ScheduleForm'
import { TemplatesTable } from '../features/settings/TemplatesTable'
import { useAppSelector } from '../hooks/redux'
import type { SettingsScope } from '../types/notification'
import { getErrorMessage } from '../utils/errors'

const GLOBAL_VALUE = 'global'

export function SettingsPage() {
  const user = useAppSelector(selectUser)
  const isSystemAdmin = user?.role === 'system_admin'
  const [scope, setScope] = useState<SettingsScope>(null)
  const centers = useHealthCenters(isSystemAdmin)
  const settings = useNotificationSettings(scope)
  const templates = useTemplates(scope)
  const error = settings.error ?? templates.error

  const scopeOptions = [
    { value: GLOBAL_VALUE, label: 'Global defaults' },
    ...(centers.data ?? []).map((center) => ({ value: String(center.id), label: center.name })),
  ]

  return (
    <Stack>
      <Title order={2}>System settings</Title>

      {isSystemAdmin && (
        <Select
          allowDeselect={false}
          data={scopeOptions}
          error={centers.isError ? 'Could not load health centers' : undefined}
          label="Scope"
          maw={360}
          onChange={(value) => setScope(value && value !== GLOBAL_VALUE ? Number(value) : null)}
          searchable
          value={scope === null ? GLOBAL_VALUE : String(scope)}
        />
      )}

      {error && (
        <Alert color="red" title="Could not load settings">
          {getErrorMessage(error)}
        </Alert>
      )}

      {(settings.isPending || templates.isPending) && <Loader aria-label="Loading settings" />}

      {settings.data && (
        <ScheduleForm
          key={`${scope}-${settings.data.source}-${settings.data.updated_at}`}
          isSystemAdmin={isSystemAdmin}
          scope={scope}
          settings={settings.data}
        />
      )}

      {templates.data && (
        <TemplatesTable
          key={scope ?? GLOBAL_VALUE}
          isSystemAdmin={isSystemAdmin}
          scope={scope}
          templates={templates.data}
        />
      )}
    </Stack>
  )
}
