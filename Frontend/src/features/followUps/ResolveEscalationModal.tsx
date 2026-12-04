import { Alert, Button, Group, Modal, Stack, Text, Textarea } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'

import type { FollowUp } from '../../types/followUp'
import { getErrorMessage } from '../../utils/errors'
import { useResolveEscalation } from './queries'

interface Props {
  followUp: FollowUp
  onClose: () => void
}

/** Render only while open. Admin only. Allowed even after the follow-up is closed. */
export function ResolveEscalationModal({ followUp, onClose }: Props) {
  const resolve = useResolveEscalation()
  const [notes, setNotes] = useState('')
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit() {
    setError(null)
    try {
      await resolve.mutateAsync({ id: followUp.id, resolutionNotes: notes.trim() })
    } catch (caught) {
      setError(getErrorMessage(caught))
      return
    }
    notifications.show({ color: 'green', message: 'Escalation resolved.' })
    onClose()
  }

  return (
    <Modal opened onClose={onClose} title="Resolve escalation">
      <Stack>
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        <Text size="sm">Resolve the active escalation for {followUp.patient.full_name}?</Text>
        <Textarea
          autosize
          data-autofocus
          label="Resolution notes"
          minRows={3}
          onChange={(event) => setNotes(event.currentTarget.value)}
          value={notes}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose} disabled={resolve.isPending}>
            Cancel
          </Button>
          <Button color="green" loading={resolve.isPending} onClick={() => void handleSubmit()}>
            Resolve
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
