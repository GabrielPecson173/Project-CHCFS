import { Alert, Button, Group, Modal, Select, Stack } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'

import { ROLE_LABELS } from '../../types/auth'
import type { FollowUp } from '../../types/followUp'
import { getErrorMessage } from '../../utils/errors'
import { useAssignFollowUp, useStaff } from './queries'

interface Props {
  followUp: FollowUp
  onClose: () => void
}

const ASSIGNABLE_ROLES = ['nurse_midwife', 'bhw'] as const

/** Render only while open. Clearing the field unassigns. */
export function AssignFollowUpModal({ followUp, onClose }: Props) {
  const assign = useAssignFollowUp()
  const staff = useStaff({ roles: [...ASSIGNABLE_ROLES] })
  const current = followUp.assigned_to
  const [value, setValue] = useState<string | null>(current ? String(current.id) : null)
  const [error, setError] = useState<string | null>(null)

  const options = (staff.data ?? []).map((member) => ({
    value: String(member.id),
    label: `${member.full_name} (${ROLE_LABELS[member.role]})`,
  }))
  // Current assignee may no longer be in the list.
  if (current && !options.some((option) => option.value === String(current.id))) {
    options.push({
      value: String(current.id),
      label: `${current.full_name} (${ROLE_LABELS[current.role]})`,
    })
  }

  const unchanged = value === (current ? String(current.id) : null)

  async function handleSubmit() {
    setError(null)
    try {
      await assign.mutateAsync({ id: followUp.id, assignedTo: value ? Number(value) : null })
    } catch (caught) {
      setError(getErrorMessage(caught))
      return
    }
    notifications.show({
      color: 'green',
      message: value ? 'Follow-up assigned.' : 'Follow-up unassigned.',
    })
    onClose()
  }

  return (
    <Modal opened onClose={onClose} title="Assign follow-up">
      <Stack>
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        {staff.isError && (
          <Alert color="red" role="alert">
            Could not load staff: {getErrorMessage(staff.error)}
          </Alert>
        )}
        <Select
          clearable
          data={options}
          disabled={staff.isPending}
          label="Assigned to"
          nothingFoundMessage="No staff found"
          onChange={setValue}
          placeholder={staff.isPending ? 'Loading…' : 'Unassigned'}
          searchable
          value={value}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose} disabled={assign.isPending}>
            Cancel
          </Button>
          <Button
            disabled={unchanged}
            loading={assign.isPending}
            onClick={() => void handleSubmit()}
          >
            Save
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
