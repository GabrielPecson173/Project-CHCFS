import { Alert, Anchor, Badge, Button, Divider, Group, Loader, Modal, Stack, Text, Textarea } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import dayjs from 'dayjs'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'

import { useInboxMessage, useInboxReply, useMarkInboxRead } from './queries'
import {
  REPLY_MAX_LENGTH,
  STATUS_LABELS,
  type NotificationStatus,
} from '../../types/notification'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'

interface Props {
  id: number
  onClose: () => void
}

const STATUS_COLORS: Record<NotificationStatus, string> = {
  queued: 'gray',
  sending: 'blue',
  sent: 'cyan',
  delivered: 'green',
  failed: 'red',
  cancelled: 'dark',
}

const formatTime = (value: string) => dayjs(value).format('DD MMM YYYY, h:mm A')

/** Render only while open. Opening marks the message read. */
export function InboxMessageModal({ id, onClose }: Props) {
  const { data, error, isPending, isError, refetch } = useInboxMessage(id)
  const { mutate: markRead } = useMarkInboxRead()
  const reply = useInboxReply()
  const marked = useRef(false)
  const [formError, setFormError] = useState<string | null>(null)

  const form = useForm({
    initialValues: { body: '' },
    validate: {
      body: (value) => {
        const text = value.trim()
        if (!text) return 'Required'
        return text.length > REPLY_MAX_LENGTH ? `Max ${REPLY_MAX_LENGTH} characters` : null
      },
    },
  })

  useEffect(() => {
    if (data && !data.is_read && !marked.current) {
      marked.current = true
      markRead(data.id)
    }
  }, [data, markRead])

  async function handleSubmit(values: { body: string }) {
    setFormError(null)
    try {
      await reply.mutateAsync({ id, body: values.body.trim() })
    } catch (err) {
      const fieldErrors = getFieldErrors(err)
      if (fieldErrors.body) form.setErrors({ body: fieldErrors.body })
      else setFormError(getErrorMessage(err))
      return
    }
    form.reset()
    notifications.show({ color: 'green', message: 'Reply queued.' })
  }

  const length = form.values.body.trim().length

  return (
    <Modal onClose={onClose} opened size="lg" title="Message">
      {isPending && <Loader aria-label="Loading message" />}

      {isError && (
        <Alert color="red" title="Could not load message">
          <Stack align="flex-start" gap="xs">
            <Text size="sm">{getErrorMessage(error)}</Text>
            <Button onClick={() => void refetch()} size="xs" variant="default">
              Retry
            </Button>
          </Stack>
        </Alert>
      )}

      {data && (
        <Stack gap="sm">
          <Stack gap={2}>
            {data.patient === null ? (
              <Text fw={600}>Unknown sender</Text>
            ) : (
              <Anchor component={Link} fw={600} to={`/patients/${data.patient}`}>
                {data.patient_name || 'Patient'}
              </Anchor>
            )}
            <Text c="dimmed" size="xs">
              {data.phone} · {data.health_center_name}
            </Text>
          </Stack>

          <Divider />

          <Stack gap={2}>
            <Group gap="xs">
              <Text fw={600} size="xs">
                Received
              </Text>
              <Text c="dimmed" size="xs">
                {formatTime(data.received_at)}
              </Text>
              {data.is_opt_out && (
                <Badge color="orange" variant="light">
                  Opt-out
                </Badge>
              )}
            </Group>
            <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
              {data.body}
            </Text>
          </Stack>

          {data.replies.map((item) => (
            <Stack gap={2} key={item.id}>
              <Group gap="xs">
                <Text fw={600} size="xs">
                  Sent
                </Text>
                <Text c="dimmed" size="xs">
                  {formatTime(item.sent_at ?? item.created_at)}
                </Text>
                <Badge color={STATUS_COLORS[item.status]} variant="light">
                  {STATUS_LABELS[item.status]}
                </Badge>
              </Group>
              <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
                {item.body}
              </Text>
              {item.last_error && (
                <Text c="red" size="xs">
                  {item.last_error}
                </Text>
              )}
            </Stack>
          ))}

          <Divider />

          {data.can_reply ? (
            <form onSubmit={form.onSubmit((values) => void handleSubmit(values))}>
              <Stack gap="xs">
                {formError && (
                  <Alert color="red" role="alert">
                    {formError}
                  </Alert>
                )}
                <Textarea
                  autosize
                  description={`${length}/${REPLY_MAX_LENGTH}`}
                  label="Reply"
                  minRows={3}
                  {...form.getInputProps('body')}
                />
                <Group justify="flex-end">
                  <Button disabled={reply.isPending} onClick={onClose} variant="default">
                    Close
                  </Button>
                  <Button loading={reply.isPending} type="submit">
                    Send reply
                  </Button>
                </Group>
              </Stack>
            </form>
          ) : (
            <Stack gap="xs">
              <Text c="dimmed" size="sm">
                {data.is_opt_out
                  ? 'Sender opted out. Reply disabled.'
                  : 'Reply not available for this message.'}
              </Text>
              <Group justify="flex-end">
                <Button onClick={onClose} variant="default">
                  Close
                </Button>
              </Group>
            </Stack>
          )}
        </Stack>
      )}
    </Modal>
  )
}
