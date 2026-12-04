import {
  Alert,
  Button,
  Group,
  Modal,
  SegmentedControl,
  Select,
  Stack,
  Text,
  Textarea,
  TextInput,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import dayjs from 'dayjs'
import { useState } from 'react'

import {
  CHANNEL_LABELS,
  MAX_CONTACT_ATTEMPTS,
  OUTCOME_LABELS,
  type ContactAttemptCreate,
  type ContactChannel,
  type ContactOutcome,
  type FollowUp,
} from '../../types/followUp'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'
import { toIso } from '../appointments/datetime'
import { useLogContactAttempt } from './queries'

interface Props {
  followUp: FollowUp
  onClose: () => void
}

interface FormValues {
  channel: ContactChannel
  outcome: ContactOutcome | null
  attempted_at: string
  notes: string
}

const CHANNEL_OPTIONS = Object.entries(CHANNEL_LABELS).map(([value, label]) => ({
  value,
  label,
}))

const OUTCOME_OPTIONS = Object.entries(OUTCOME_LABELS).map(([value, label]) => ({
  value,
  label,
}))

/** Render only while open. Blank time means now (server default). */
export function LogAttemptModal({ followUp, onClose }: Props) {
  const log = useLogContactAttempt()
  const [formError, setFormError] = useState<string | null>(null)

  const form = useForm<FormValues>({
    initialValues: { channel: 'call', outcome: null, attempted_at: '', notes: '' },
    validate: {
      outcome: (value) => (value ? null : 'Required'),
      attempted_at: (value) =>
        value && dayjs(value).isAfter(dayjs()) ? 'Cannot be in the future' : null,
    },
  })

  async function handleSubmit(values: FormValues) {
    setFormError(null)
    if (!values.outcome) return
    const payload: ContactAttemptCreate = {
      channel: values.channel,
      outcome: values.outcome,
      notes: values.notes.trim(),
    }
    if (values.attempted_at) payload.attempted_at = toIso(values.attempted_at)

    try {
      await log.mutateAsync({ id: followUp.id, payload })
    } catch (error) {
      const known = Object.fromEntries(
        Object.entries(getFieldErrors(error)).filter(([field]) => field in values),
      )
      if (Object.keys(known).length > 0) form.setErrors(known)
      else setFormError(getErrorMessage(error))
      return
    }
    notifications.show({ color: 'green', message: 'Contact attempt logged.' })
    onClose()
  }

  return (
    <Modal opened onClose={onClose} title="Log contact attempt">
      <form onSubmit={form.onSubmit((values) => void handleSubmit(values))}>
        <Stack>
          {formError && (
            <Alert color="red" role="alert">
              {formError}
            </Alert>
          )}
          <Text c="dimmed" size="sm">
            Attempt {followUp.attempt_count + 1} of {MAX_CONTACT_ATTEMPTS}
          </Text>
          <div>
            <Text component="label" fw={500} size="sm">
              Channel
            </Text>
            <SegmentedControl
              data={CHANNEL_OPTIONS}
              fullWidth
              onChange={(value) => form.setFieldValue('channel', value as ContactChannel)}
              value={form.values.channel}
            />
          </div>
          <Select
            data={OUTCOME_OPTIONS}
            label="Outcome"
            withAsterisk
            {...form.getInputProps('outcome')}
          />
          <TextInput
            description="Leave blank for now."
            label="When"
            type="datetime-local"
            {...form.getInputProps('attempted_at')}
          />
          <Textarea autosize label="Notes" minRows={2} {...form.getInputProps('notes')} />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose} disabled={log.isPending}>
              Cancel
            </Button>
            <Button loading={log.isPending} type="submit">
              Log attempt
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
