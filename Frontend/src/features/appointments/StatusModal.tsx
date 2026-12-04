import { Alert, Button, Group, Modal, Stack, Text } from '@mantine/core'
import { notifications } from '@mantine/notifications'

import { STATUS_LABELS, type Appointment, type AppointmentStatus } from '../../types/appointment'
import { getErrorMessage } from '../../utils/errors'
import { useChangeStatus } from './queries'

interface Props {
  appointment: Appointment
  status: AppointmentStatus
  onClose: () => void
}

export function StatusModal({ appointment, status, onClose }: Props) {
  const change = useChangeStatus()
  const label = STATUS_LABELS[status]

  return (
    <Modal onClose={onClose} opened title={`Mark as ${label.toLowerCase()}`}>
      <Stack>
        {change.isError && (
          <Alert color="red" role="alert">
            {getErrorMessage(change.error)}
          </Alert>
        )}
        <Text size="sm">
          Change {appointment.patient.full_name}'s {appointment.appointment_type.name}{' '}
          appointment to {label}?
        </Text>
        {status === 'missed' && (
          <Text c="dimmed" size="sm">
            A follow-up task is added if none exists.
          </Text>
        )}
        <Group justify="flex-end">
          <Button disabled={change.isPending} onClick={onClose} variant="default">
            Back
          </Button>
          <Button
            loading={change.isPending}
            onClick={() =>
              change.mutate(
                { id: appointment.id, status },
                {
                  onSuccess: () => {
                    notifications.show({ color: 'green', message: `Marked ${label}.` })
                    onClose()
                  },
                },
              )
            }
          >
            Confirm
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
