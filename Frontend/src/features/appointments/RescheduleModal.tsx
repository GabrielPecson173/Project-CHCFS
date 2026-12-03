import { Alert, Button, Group, Modal, Stack, Text, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import dayjs from 'dayjs'

import type { Appointment } from '../../types/appointment'
import { getErrorMessage } from '../../utils/errors'
import { toIso } from './datetime'
import { useReschedule } from './queries'

interface Props {
  appointment: Appointment
  onClose: () => void
}

export function RescheduleModal({ appointment, onClose }: Props) {
  const reschedule = useReschedule()
  const form = useForm({
    initialValues: { scheduled_at: '' },
    validate: {
      scheduled_at: (value) =>
        value && dayjs(value).isAfter(dayjs()) ? null : 'Pick a future date and time',
    },
  })

  return (
    <Modal onClose={onClose} opened title="Reschedule appointment">
      <form
        onSubmit={form.onSubmit(({ scheduled_at }) =>
          reschedule.mutate(
            { id: appointment.id, scheduledAt: toIso(scheduled_at) },
            {
              onSuccess: () => {
                notifications.show({ color: 'green', message: 'Appointment rescheduled.' })
                onClose()
              },
            },
          ),
        )}
      >
        <Stack>
          {reschedule.isError && (
            <Alert color="red" role="alert">
              {getErrorMessage(reschedule.error)}
            </Alert>
          )}
          <Text size="sm">
            {appointment.patient.full_name}, {appointment.appointment_type.name}. Current:{' '}
            {dayjs(appointment.scheduled_at).format('DD MMM YYYY, h:mm A')}
          </Text>
          <TextInput
            data-autofocus
            label="New date and time"
            required
            type="datetime-local"
            {...form.getInputProps('scheduled_at')}
          />
          <Group justify="flex-end">
            <Button disabled={reschedule.isPending} onClick={onClose} variant="default">
              Cancel
            </Button>
            <Button loading={reschedule.isPending} type="submit">
              Reschedule
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
