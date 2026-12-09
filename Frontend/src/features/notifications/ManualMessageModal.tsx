import {
  Alert,
  Button,
  Checkbox,
  Group,
  Loader,
  Modal,
  SegmentedControl,
  Stack,
  Text,
  TextInput,
  Textarea,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'

import { useSendManualMessage } from './queries'
import { usePatientPreferences } from '../patients/queries'
import {
  BODY_MAX_LENGTH,
  OVERRIDE_REASON_MAX_LENGTH,
  SMS_MAX_LENGTH,
  SUBJECT_MAX_LENGTH,
} from '../../types/notification'
import { CHANNEL_LABELS, type Patient, type PreferredChannel } from '../../types/patient'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'

interface Props {
  patient: Patient
  /** Show the send-outside-window option. Backend enforces the role. */
  canOverride: boolean
  onClose: () => void
}

interface Values {
  channel: PreferredChannel
  subject: string
  body: string
  urgent: boolean
  reason: string
}

/** Render only while open. */
export function ManualMessageModal({ patient, canOverride, onClose }: Props) {
  const { data: preference, isPending, isError, error, refetch } = usePatientPreferences(patient.id)
  const send = useSendManualMessage()
  const [formError, setFormError] = useState<string | null>(null)

  const form = useForm<Values>({
    initialValues: {
      channel: patient.contact_number ? 'sms' : 'email',
      subject: '',
      body: '',
      urgent: false,
      reason: '',
    },
    validate: {
      subject: (value, values) =>
        values.channel === 'email' && !value.trim() ? 'Required' : null,
      body: (value, values) => {
        const text = value.trim()
        if (!text) return 'Required'
        const max = values.channel === 'sms' ? SMS_MAX_LENGTH : BODY_MAX_LENGTH
        return text.length > max ? `Max ${max} characters` : null
      },
      reason: (value, values) => (values.urgent && !value.trim() ? 'Required' : null),
    },
  })

  const { channel, urgent } = form.values
  const hasRecipient = channel === 'sms' ? Boolean(patient.contact_number) : Boolean(patient.email)
  const consent = preference?.consent_status
  const blocked = consent !== undefined && consent !== 'granted'
  const maxLength = channel === 'sms' ? SMS_MAX_LENGTH : BODY_MAX_LENGTH

  async function handleSubmit(values: Values) {
    setFormError(null)
    try {
      await send.mutateAsync({
        patient: patient.id,
        channel: values.channel,
        body: values.body.trim(),
        ...(values.channel === 'email' ? { subject: values.subject.trim() } : {}),
        ...(values.urgent ? { urgent: true, reason: values.reason.trim() } : {}),
      })
    } catch (err) {
      const fieldErrors = getFieldErrors(err)
      const known = (['channel', 'subject', 'body', 'reason'] as const).filter(
        (name) => fieldErrors[name],
      )
      if (known.length > 0) {
        form.setErrors(Object.fromEntries(known.map((name) => [name, fieldErrors[name]])))
      } else {
        setFormError(getErrorMessage(err))
      }
      return
    }
    notifications.show({ color: 'green', message: 'Message queued.' })
    onClose()
  }

  return (
    <Modal onClose={onClose} opened size="lg" title={`Message ${patient.full_name}`}>
      {isPending && <Loader aria-label="Loading consent" />}

      {isError && (
        <Alert color="red" title="Could not load consent">
          <Stack align="flex-start" gap="xs">
            <Text size="sm">{getErrorMessage(error)}</Text>
            <Button onClick={() => void refetch()} size="xs" variant="default">
              Retry
            </Button>
          </Stack>
        </Alert>
      )}

      {preference && blocked && (
        <Stack gap="xs">
          <Alert color="orange" title="Cannot message this patient">
            {consent === 'declined'
              ? 'Patient declined messages.'
              : 'Patient has not given consent yet. Record consent first.'}
          </Alert>
          <Group justify="flex-end">
            <Button onClick={onClose} variant="default">
              Close
            </Button>
          </Group>
        </Stack>
      )}

      {preference && !blocked && (
        <form onSubmit={form.onSubmit((values) => void handleSubmit(values))}>
          <Stack gap="sm">
            {formError && (
              <Alert color="red" role="alert">
                {formError}
              </Alert>
            )}

            <SegmentedControl
              data={(Object.keys(CHANNEL_LABELS) as PreferredChannel[]).map((value) => ({
                value,
                label: CHANNEL_LABELS[value],
              }))}
              {...form.getInputProps('channel')}
            />

            <Text c={hasRecipient ? 'dimmed' : 'red'} size="sm">
              {hasRecipient
                ? `To: ${channel === 'sms' ? patient.contact_number : patient.email}`
                : `Patient has no ${channel === 'sms' ? 'mobile number' : 'email'} on file.`}
            </Text>

            {channel === 'email' && (
              <TextInput
                label="Subject"
                maxLength={SUBJECT_MAX_LENGTH}
                {...form.getInputProps('subject')}
              />
            )}

            <Textarea
              autosize
              description={`${form.values.body.trim().length}/${maxLength}`}
              label="Message"
              minRows={4}
              {...form.getInputProps('body')}
            />

            {canOverride && (
              <Stack gap="xs">
                <Checkbox
                  label="Send immediately, even outside permitted hours"
                  {...form.getInputProps('urgent', { type: 'checkbox' })}
                />
                {urgent && (
                  <TextInput
                    description="Saved with the message and the audit log."
                    label="Reason"
                    maxLength={OVERRIDE_REASON_MAX_LENGTH}
                    {...form.getInputProps('reason')}
                  />
                )}
              </Stack>
            )}

            {!urgent && (
              <Text c="dimmed" size="xs">
                Held until the send window opens when sent outside it.
              </Text>
            )}

            <Group justify="flex-end">
              <Button disabled={send.isPending} onClick={onClose} variant="default">
                Cancel
              </Button>
              <Button disabled={!hasRecipient} loading={send.isPending} type="submit">
                Send
              </Button>
            </Group>
          </Stack>
        </form>
      )}
    </Modal>
  )
}
