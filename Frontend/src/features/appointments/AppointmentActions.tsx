import { Button, Menu } from '@mantine/core'

import { STATUS_LABELS, type Appointment } from '../../types/appointment'
import type { Dialog } from './dialog'
import { FOLLOW_UP_STATUSES, TRANSITIONS } from './status'

interface Props {
  appointment: Appointment
  onAction: (dialog: Dialog) => void
}

export function AppointmentActions({ appointment, onAction }: Props) {
  const transitions = TRANSITIONS[appointment.status] ?? []
  const isOpen = transitions.length > 0
  const canFollowUp = FOLLOW_UP_STATUSES.includes(appointment.status)
  if (!isOpen && appointment.status !== 'missed') return null

  return (
    <Menu position="bottom-end">
      <Menu.Target>
        <Button size="compact-sm" variant="default">
          Actions
        </Button>
      </Menu.Target>
      <Menu.Dropdown>
        {isOpen && (
          <Menu.Item onClick={() => onAction({ kind: 'edit', appointment })}>Edit</Menu.Item>
        )}
        <Menu.Item onClick={() => onAction({ kind: 'reschedule', appointment })}>
          Reschedule
        </Menu.Item>
        {transitions.map((status) => (
          <Menu.Item key={status} onClick={() => onAction({ kind: 'status', appointment, status })}>
            Mark {STATUS_LABELS[status].toLowerCase()}
          </Menu.Item>
        ))}
        {canFollowUp && (
          <>
            <Menu.Divider />
            <Menu.Item onClick={() => onAction({ kind: 'follow-up', appointment })}>
              Create follow-up
            </Menu.Item>
          </>
        )}
      </Menu.Dropdown>
    </Menu>
  )
}
