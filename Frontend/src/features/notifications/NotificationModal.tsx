import { Alert, Button, Group, Modal, Stack, Text } from '@mantine/core'
import dayjs from 'dayjs'

import { useNotificationAction } from './queries'
import {
  KIND_LABELS,
  RETRYABLE_KINDS,
  STATUS_LABELS,
  type NotificationAction,
  type OutboundNotification,
} from '../../types/notification'
import { getErrorMessage } from '../../utils/errors'

interface Props {
  notification: OutboundNotification
  canManage: boolean
  onClose: () => void
}

const formatTime = (value: string) => dayjs(value).format('DD MMM YYYY, h:mm A')

export function NotificationModal({ notification, canManage, onClose }: Props) {
  const { mutate, error, isPending } = useNotificationAction()
  const { id, status } = notification

  const run = (action: NotificationAction) => mutate({ id, action }, { onSuccess: onClose })

  const times = [
    ['Created', notification.created_at],
    ['Next attempt', status === 'queued' ? notification.next_attempt_at : null],
    ['Sent', notification.sent_at],
    ['Delivered', notification.delivered_at],
    ['Failed', notification.failed_at],
  ] as const

  return (
    <Modal onClose={onClose} opened title={KIND_LABELS[notification.kind]}>
      <Stack gap="xs">
        <Text size="sm">
          {notification.recipient_name} · {notification.recipient}
        </Text>
        <Text size="sm">
          {STATUS_LABELS[status]} · Attempts: {notification.attempts}
        </Text>
        {times.map(
          ([label, value]) =>
            value && (
              <Text c="dimmed" key={label} size="xs">
                {label}: {formatTime(value)}
              </Text>
            ),
        )}
        {notification.sent_by_name && (
          <Text c="dimmed" size="xs">
            Sent by: {notification.sent_by_name}
          </Text>
        )}
        {notification.urgent_override && (
          <Alert color="orange" title="Sent outside the send window">
            {notification.override_reason}
          </Alert>
        )}
        {notification.subject && <Text fw={600}>{notification.subject}</Text>}
        <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
          {notification.body}
        </Text>
        {notification.last_error && <Alert color="orange">{notification.last_error}</Alert>}
        {error && <Alert color="red">{getErrorMessage(error)}</Alert>}
        {canManage &&
          (status === 'queued' ||
            (status === 'failed' && RETRYABLE_KINDS.includes(notification.kind))) && (
          <Group justify="flex-end">
            {status === 'failed' ? (
              <Button loading={isPending} onClick={() => run('retry')}>
                Retry send
              </Button>
            ) : (
              <Button color="red" loading={isPending} onClick={() => run('cancel')}>
                Cancel message
              </Button>
            )}
          </Group>
        )}
      </Stack>
    </Modal>
  )
}
