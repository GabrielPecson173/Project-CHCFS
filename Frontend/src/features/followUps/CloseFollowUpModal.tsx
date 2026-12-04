import { Alert, Button, Group, Modal, Select, Stack, Text } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'

import {
  CLOSURE_REASON_LABELS,
  type ClosureReason,
  type FollowUp,
} from '../../types/followUp'
import { getErrorMessage } from '../../utils/errors'
import { useCloseFollowUp } from './queries'

interface Props {
  followUp: FollowUp
  onClose: () => void
}

const REASON_OPTIONS = Object.entries(CLOSURE_REASON_LABELS).map(([value, label]) => ({
  value,
  label,
}))

/** Render only while open. */
export function CloseFollowUpModal({ followUp, onClose }: Props) {
  const close = useCloseFollowUp()
  const [reason, setReason] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit() {
    if (!reason) {
      setError('Choose a closure reason.')
      return
    }
    setError(null)
    try {
      await close.mutateAsync({ id: followUp.id, reason: reason as ClosureReason })
    } catch (caught) {
      setError(getErrorMessage(caught))
      return
    }
    notifications.show({ color: 'green', message: 'Follow-up closed.' })
    onClose()
  }

  return (
    <Modal opened onClose={onClose} title="Close follow-up">
      <Stack>
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        <Text size="sm">
          Close follow-up for {followUp.patient.full_name}? An active escalation stays open
          until an admin resolves it.
        </Text>
        <Select
          data={REASON_OPTIONS}
          label="Closure reason"
          onChange={setReason}
          value={reason}
          withAsterisk
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose} disabled={close.isPending}>
            Cancel
          </Button>
          <Button color="red" loading={close.isPending} onClick={() => void handleSubmit()}>
            Close follow-up
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
