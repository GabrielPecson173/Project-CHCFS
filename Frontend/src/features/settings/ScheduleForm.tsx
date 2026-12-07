import { Alert, Badge, Button, Group, NumberInput, Paper, Stack, Switch, TextInput, Title } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'

import {
  REMINDER_MAX_HOURS,
  SOURCE_LABELS,
  type NotificationSettings,
  type NotificationSettingsUpdate,
  type SettingsScope,
} from '../../types/notification'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'
import { useRevertNotificationSettings, useSaveNotificationSettings } from './queries'
import { isSavedHere, revertLabel } from './revert'

interface Props {
  scope: SettingsScope
  isSystemAdmin: boolean
  settings: NotificationSettings
}

const REMINDERS = [
  { label: 'First reminder', enabled: 'first_reminder_enabled', hours: 'first_reminder_hours' },
  { label: 'Second reminder', enabled: 'second_reminder_enabled', hours: 'second_reminder_hours' },
] as const

const validHours = (value: number) =>
  Number.isInteger(value) && value >= 1 && value <= REMINDER_MAX_HOURS
    ? null
    : `Whole number, 1 to ${REMINDER_MAX_HOURS}`

/** Remount (key) when settings change. */
export function ScheduleForm({ scope, isSystemAdmin, settings }: Props) {
  const save = useSaveNotificationSettings(scope)
  const revert = useRevertNotificationSettings(scope)
  const isBusy = save.isPending || revert.isPending

  const form = useForm<NotificationSettingsUpdate>({
    initialValues: {
      booking_notice_enabled: settings.booking_notice_enabled,
      first_reminder_enabled: settings.first_reminder_enabled,
      first_reminder_hours: settings.first_reminder_hours,
      second_reminder_enabled: settings.second_reminder_enabled,
      second_reminder_hours: settings.second_reminder_hours,
      send_window_start: settings.send_window_start.slice(0, 5),
      send_window_end: settings.send_window_end.slice(0, 5),
    },
    validate: {
      first_reminder_hours: (value, values) =>
        validHours(value) ??
        (value > values.second_reminder_hours ? null : 'Must be more than second reminder'),
      second_reminder_hours: validHours,
      send_window_start: (value) => (value ? null : 'Required'),
      send_window_end: (value, values) =>
        value > values.send_window_start ? null : 'Must be after start',
    },
  })

  async function handleSubmit(values: NotificationSettingsUpdate) {
    try {
      await save.mutateAsync(values)
    } catch (error) {
      form.setErrors(getFieldErrors(error))
      return
    }
    notifications.show({ color: 'green', message: 'Schedule saved.' })
  }

  const error = save.error ?? revert.error

  return (
    <Paper withBorder p="md">
      <form onSubmit={form.onSubmit((values) => void handleSubmit(values))}>
        <Stack>
          <Group justify="space-between">
            <Title order={4}>Schedule</Title>
            <Badge variant="light">{SOURCE_LABELS[settings.source]}</Badge>
          </Group>

          {error && (
            <Alert color="red" role="alert">
              {getErrorMessage(error)}
            </Alert>
          )}

          <Switch
            label="Send booking notice"
            {...form.getInputProps('booking_notice_enabled', { type: 'checkbox' })}
          />

          {REMINDERS.map((reminder) => (
            <Group key={reminder.enabled} align="flex-end">
              <NumberInput
                allowDecimal={false}
                label={`${reminder.label} (hours before)`}
                max={REMINDER_MAX_HOURS}
                min={1}
                w={240}
                {...form.getInputProps(reminder.hours)}
              />
              <Switch
                label="Enabled"
                mb={8}
                {...form.getInputProps(reminder.enabled, { type: 'checkbox' })}
              />
            </Group>
          ))}

          <Group align="flex-start">
            <TextInput label="Send from" type="time" {...form.getInputProps('send_window_start')} />
            <TextInput label="Send until" type="time" {...form.getInputProps('send_window_end')} />
          </Group>

          <Group justify="flex-end">
            {isSavedHere(settings.source, scope, isSystemAdmin) && (
              <Button
                disabled={isBusy}
                loading={revert.isPending}
                onClick={() => revert.mutate(undefined)}
                variant="default"
              >
                {revertLabel(scope, isSystemAdmin)}
              </Button>
            )}
            <Button disabled={isBusy} loading={save.isPending} type="submit">
              Save schedule
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  )
}
