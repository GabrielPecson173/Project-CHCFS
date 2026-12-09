import {
  ActionIcon,
  Badge,
  Button,
  Divider,
  Group,
  Indicator,
  Loader,
  Popover,
  ScrollArea,
  Stack,
  Text,
  UnstyledButton,
} from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import { IconBell } from '@tabler/icons-react'
import dayjs from 'dayjs'
import { Link } from 'react-router'

import {
  KIND_LABELS,
  STATUS_LABELS,
  type NotificationFeedItem,
} from '../../types/notification'
import {
  useAlertSummary,
  useMarkAllNotificationsRead,
  useMarkNotificationRead,
  useNotificationFeed,
} from './queries'

const FEED_LIMIT = 20

function FeedItem({
  item,
  onRead,
}: {
  item: NotificationFeedItem
  onRead: (id: number) => void
}) {
  return (
    <UnstyledButton
      w="100%"
      px="sm"
      py="xs"
      bg={item.is_read ? undefined : 'var(--mantine-color-blue-light)'}
      onClick={() => {
        if (!item.is_read) onRead(item.id)
      }}
    >
      <Group justify="space-between" wrap="nowrap" align="flex-start" gap="xs">
        <Stack gap={2} style={{ minWidth: 0 }}>
          <Text size="sm" fw={item.is_read ? 400 : 600} truncate>
            {KIND_LABELS[item.kind]} · {item.recipient_name || item.recipient}
          </Text>
          <Text size="xs" c="dimmed" lineClamp={2}>
            {item.body}
          </Text>
          <Text size="xs" c="dimmed">
            {dayjs(item.created_at).format('MMM D, h:mm A')}
          </Text>
        </Stack>
        <Badge
          color={item.status === 'failed' ? 'red' : 'gray'}
          size="xs"
          variant="light"
          style={{ flexShrink: 0 }}
        >
          {STATUS_LABELS[item.status]}
        </Badge>
      </Group>
    </UnstyledButton>
  )
}

export function AlertsMenu() {
  const [opened, { close, toggle }] = useDisclosure()
  const { data: summary } = useAlertSummary()
  const feed = useNotificationFeed(opened)
  const markRead = useMarkNotificationRead()
  const markAllRead = useMarkAllNotificationsRead()

  const unread = summary?.unread_notifications ?? 0
  const alerts = [
    {
      label: 'Overdue follow-ups',
      count: summary?.overdue_follow_ups ?? 0,
      to: '/follow-ups?view=overdue',
    },
    {
      label: 'Escalated follow-ups',
      count: summary?.escalated_follow_ups ?? 0,
      to: '/follow-ups?view=escalated',
    },
    {
      label: 'Failed messages (7 days)',
      count: summary?.failed_notifications ?? 0,
      to: '/notifications?status=failed',
    },
  ].filter((alert) => alert.count > 0)

  // Failed messages already show in the feed as unread. Not added twice.
  const total =
    unread + (summary?.overdue_follow_ups ?? 0) + (summary?.escalated_follow_ups ?? 0)
  const items = feed.data?.results.slice(0, FEED_LIMIT) ?? []

  return (
    <Popover opened={opened} onChange={(next) => !next && close()} position="bottom-end" width={380} shadow="md">
      <Popover.Target>
        <Indicator color="red" disabled={total === 0} label={total > 99 ? '99+' : total} size={16}>
          <ActionIcon aria-label={`Notifications: ${total}`} onClick={toggle} size="lg" variant="default">
            <IconBell size={18} />
          </ActionIcon>
        </Indicator>
      </Popover.Target>
      <Popover.Dropdown p={0}>
        <Group justify="space-between" px="sm" py="xs">
          <Text fw={600}>Notifications</Text>
          <Button
            size="compact-xs"
            variant="subtle"
            disabled={unread === 0}
            loading={markAllRead.isPending}
            onClick={() => markAllRead.mutate()}
          >
            Mark all read
          </Button>
        </Group>

        {alerts.length > 0 && (
          <>
            <Divider />
            <Stack gap={0}>
              {alerts.map((alert) => (
                <UnstyledButton
                  component={Link}
                  key={alert.to}
                  to={alert.to}
                  onClick={close}
                  px="sm"
                  py={6}
                >
                  <Group justify="space-between">
                    <Text size="sm">{alert.label}</Text>
                    <Badge color="red">{alert.count}</Badge>
                  </Group>
                </UnstyledButton>
              ))}
            </Stack>
          </>
        )}

        <Divider />
        <ScrollArea.Autosize mah={420}>
          {feed.isPending && (
            <Group justify="center" p="md">
              <Loader size="sm" />
            </Group>
          )}
          {feed.isError && (
            <Text c="red" size="sm" p="sm" role="alert">
              Could not load notifications.
            </Text>
          )}
          {feed.isSuccess && items.length === 0 && (
            <Text c="dimmed" size="sm" p="sm">
              No notifications.
            </Text>
          )}
          {items.map((item) => (
            <FeedItem key={item.id} item={item} onRead={(id) => markRead.mutate(id)} />
          ))}
        </ScrollArea.Autosize>

        <Divider />
        <Button component={Link} to="/notifications" variant="subtle" fullWidth radius={0} onClick={close}>
          See all notifications
        </Button>
      </Popover.Dropdown>
    </Popover>
  )
}
