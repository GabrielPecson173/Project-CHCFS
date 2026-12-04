import { Alert, Button, Group, Modal, Stack, Textarea } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'

import type { FollowUp } from '../../types/followUp'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'
import { useEscalateFollowUp } from './queries'

interface Props {
  followUp: FollowUp
  onClose: () => void
}

interface FormValues {
  reason: string
}

/** Render only while open. */
export function EscalateFollowUpModal({ followUp, onClose }: Props) {
  const escalate = useEscalateFollowUp()
  const [formError, setFormError] = useState<string | null>(null)

  const form = useForm<FormValues>({
    initialValues: { reason: '' },
    validate: { reason: (value) => (value.trim() ? null : 'Required') },
  })

  async function handleSubmit(values: FormValues) {
    setFormError(null)
    try {
      await escalate.mutateAsync({ id: followUp.id, reason: values.reason.trim() })
    } catch (error) {
      const known = Object.fromEntries(
        Object.entries(getFieldErrors(error)).filter(([field]) => field in values),
      )
      if (Object.keys(known).length > 0) form.setErrors(known)
      else setFormError(getErrorMessage(error))
      return
    }
    notifications.show({ color: 'green', message: 'Follow-up escalated.' })
    onClose()
  }

  return (
    <Modal opened onClose={onClose} title="Escalate follow-up">
      <form onSubmit={form.onSubmit((values) => void handleSubmit(values))}>
        <Stack>
          {formError && (
            <Alert color="red" role="alert">
              {formError}
            </Alert>
          )}
          <Textarea
            autosize
            data-autofocus
            label="Reason"
            minRows={3}
            withAsterisk
            {...form.getInputProps('reason')}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose} disabled={escalate.isPending}>
              Cancel
            </Button>
            <Button color="orange" loading={escalate.isPending} type="submit">
              Escalate
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
