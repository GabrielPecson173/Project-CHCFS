import { Alert, Button, Group, Modal, Select, Stack, Text } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import dayjs from 'dayjs'
import { useState } from 'react'
import { useNavigate } from 'react-router'

import type { Appointment } from '../../types/appointment'
import { ROLE_LABELS } from '../../types/auth'
import { getErrorMessage } from '../../utils/errors'
import { useCreateFollowUp, useStaff } from './queries'

interface Props {
  appointment: Appointment
  onClose: () => void
}

const ASSIGNABLE_ROLES = ['nurse_midwife', 'bhw'] as const

/** Render only while open. Opens the new follow-up on success. */
export function CreateFollowUpModal({ appointment, onClose }: Props) {
  const navigate = useNavigate()
  const create = useCreateFollowUp()
  const staff = useStaff({ roles: [...ASSIGNABLE_ROLES] })
  const [assignee, setAssignee] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const options = (staff.data ?? []).map((member) => ({
    value: String(member.id),
    label: `${member.full_name} (${ROLE_LABELS[member.role]})`,
  }))

  async function handleSubmit() {
    setError(null)
    try {
      const followUp = await create.mutateAsync({
        appointment: appointment.id,
        assigned_to: assignee ? Number(assignee) : null,
      })
      notifications.show({ color: 'green', message: 'Follow-up created.' })
      onClose()
      void navigate(`/follow-ups/${followUp.id}`)
    } catch (caught) {
      setError(getErrorMessage(caught))
    }
  }

  return (
    <Modal opened onClose={onClose} title="Create follow-up">
      <Stack>
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        <Text size="sm">
          Follow up with {appointment.patient.full_name} for the{' '}
          {appointment.appointment_type.name} appointment on{' '}
          {dayjs(appointment.scheduled_at).format('DD MMM YYYY, h:mm A')}?
        </Text>
        <Select
          clearable
          data={options}
          disabled={staff.isPending}
          label="Assign to (optional)"
          nothingFoundMessage="No staff found"
          onChange={setAssignee}
          placeholder={staff.isPending ? 'Loading…' : 'Unassigned'}
          searchable
          value={assignee}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose} disabled={create.isPending}>
            Cancel
          </Button>
          <Button loading={create.isPending} onClick={() => void handleSubmit()}>
            Create
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
