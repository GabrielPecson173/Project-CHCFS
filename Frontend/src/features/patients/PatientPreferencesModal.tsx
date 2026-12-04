import { Alert, Button, Group, Modal, Select, Stack, Text } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'

import {
  CHANNEL_LABELS,
  CONSENT_LABELS,
  LANGUAGE_LABELS,
  type ConsentStatus,
  type MessageLanguage,
  type PatientPreference,
  type PreferredChannel,
} from '../../types/patient'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'
import { useUpdatePatientPreferences } from './queries'

interface Props {
  patientId: number
  preference: PatientPreference
  onClose: () => void
}

interface FormValues {
  preferred_channel: PreferredChannel
  language: MessageLanguage
  consent_status: ConsentStatus
}

const toOptions = (labels: Record<string, string>) =>
  Object.entries(labels).map(([value, label]) => ({ value, label }))

const CHANNEL_OPTIONS = toOptions(CHANNEL_LABELS)
const LANGUAGE_OPTIONS = toOptions(LANGUAGE_LABELS)
const CONSENT_OPTIONS = toOptions(CONSENT_LABELS)

/** Render only while open. */
export function PatientPreferencesModal({ patientId, preference, onClose }: Props) {
  const update = useUpdatePatientPreferences(patientId)
  const [formError, setFormError] = useState<string | null>(null)

  const form = useForm<FormValues>({
    initialValues: {
      preferred_channel: preference.preferred_channel,
      language: preference.language,
      consent_status: preference.consent_status,
    },
  })

  async function handleSubmit(values: FormValues) {
    setFormError(null)
    try {
      await update.mutateAsync(values)
    } catch (error) {
      const known = Object.fromEntries(
        Object.entries(getFieldErrors(error)).filter(([field]) => field in values),
      )
      if (Object.keys(known).length > 0) {
        form.setErrors(known)
      } else {
        setFormError(getErrorMessage(error))
      }
      return
    }
    notifications.show({ color: 'green', message: 'Preferences saved.' })
    onClose()
  }

  return (
    <Modal opened onClose={onClose} title="Communication preferences">
      <form onSubmit={form.onSubmit((values) => void handleSubmit(values))}>
        <Stack>
          {formError && (
            <Alert color="red" role="alert">
              {formError}
            </Alert>
          )}
          <Select
            allowDeselect={false}
            data={CHANNEL_OPTIONS}
            label="Preferred channel"
            value={form.values.preferred_channel}
            error={form.errors.preferred_channel}
            onChange={(value) =>
              value && form.setFieldValue('preferred_channel', value as PreferredChannel)
            }
          />
          <Select
            allowDeselect={false}
            data={LANGUAGE_OPTIONS}
            label="Message language"
            value={form.values.language}
            error={form.errors.language}
            onChange={(value) =>
              value && form.setFieldValue('language', value as MessageLanguage)
            }
          />
          <Select
            allowDeselect={false}
            data={CONSENT_OPTIONS}
            label="Consent to receive messages"
            value={form.values.consent_status}
            error={form.errors.consent_status}
            onChange={(value) =>
              value && form.setFieldValue('consent_status', value as ConsentStatus)
            }
          />
          <Text size="xs" c="dimmed">
            Messages are sent only while consent is granted.
          </Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose} disabled={update.isPending}>
              Cancel
            </Button>
            <Button type="submit" loading={update.isPending}>
              Save
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
