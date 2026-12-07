import { Alert, Button, Group, Modal, Stack, Text, Textarea, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'

import { CHANNEL_LABELS, LANGUAGE_LABELS } from '../../types/patient'
import {
  BODY_MAX_LENGTH,
  KIND_LABELS,
  PLACEHOLDERS,
  SUBJECT_MAX_LENGTH,
  type MessageTemplate,
  type SettingsScope,
  type TemplateWrite,
} from '../../types/notification'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'
import { useRevertTemplate, useSaveTemplate } from './queries'
import { isSavedHere, revertLabel } from './revert'

interface Props {
  scope: SettingsScope
  isSystemAdmin: boolean
  template: MessageTemplate
  onClose: () => void
}

/** Render only while open. */
export function TemplateModal({ scope, isSystemAdmin, template, onClose }: Props) {
  const save = useSaveTemplate(scope, template)
  const revert = useRevertTemplate(scope, template)
  const isEmail = template.channel === 'email'
  const isBusy = save.isPending || revert.isPending

  const form = useForm<TemplateWrite>({
    initialValues: { subject: template.subject, body: template.body },
    validate: {
      subject: (value) => (!isEmail || value.trim() ? null : 'Required'),
      body: (value) => (value.trim() ? null : 'Required'),
    },
  })

  async function handleSubmit(values: TemplateWrite) {
    try {
      await save.mutateAsync(values)
    } catch (error) {
      form.setErrors(getFieldErrors(error))
      return
    }
    notifications.show({ color: 'green', message: 'Template saved.' })
    onClose()
  }

  const error = save.error ?? revert.error
  const title = [
    KIND_LABELS[template.kind],
    CHANNEL_LABELS[template.channel],
    LANGUAGE_LABELS[template.language],
  ].join(' · ')

  return (
    <Modal onClose={onClose} opened size="lg" title={title}>
      <form onSubmit={form.onSubmit((values) => void handleSubmit(values))}>
        <Stack>
          {error && (
            <Alert color="red" role="alert">
              {getErrorMessage(error)}
            </Alert>
          )}
          {isEmail && (
            <TextInput
              label="Subject"
              maxLength={SUBJECT_MAX_LENGTH}
              {...form.getInputProps('subject')}
            />
          )}
          <Textarea
            autosize
            description={`${form.values.body.length} / ${BODY_MAX_LENGTH} characters`}
            label="Message"
            maxLength={BODY_MAX_LENGTH}
            minRows={5}
            {...form.getInputProps('body')}
          />
          <Text c="dimmed" size="xs">
            Placeholders: {PLACEHOLDERS.map((name) => `{${name}}`).join(' ')}
          </Text>
          <Group justify="flex-end">
            {isSavedHere(template.source, scope, isSystemAdmin) && (
              <Button
                disabled={isBusy}
                loading={revert.isPending}
                onClick={() => revert.mutate(undefined, { onSuccess: onClose })}
                variant="default"
              >
                {revertLabel(scope, isSystemAdmin)}
              </Button>
            )}
            <Button disabled={isBusy} loading={save.isPending} type="submit">
              Save
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
