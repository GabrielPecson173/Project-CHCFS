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
import { IconMessage } from '@tabler/icons-react'
import dayjs from 'dayjs'
import { useState } from 'react'
import { Link } from 'react-router'

import type { InboundMessage } from '../../types/notification'
import { InboxMessageModal } from './InboxMessageModal'
import { useAlertSummary, useInbox } from './queries'

function MessageItem({ message, onOpen }: { message: InboundMessage; onOpen: () => void }) {
  return (
    <UnstyledButton
      w="100%"
      px="sm"
      py="xs"
      bg={message.is_read ? undefined : 'var(--mantine-color-blue-light)'}
      onClick={onOpen}
    >
      <Stack gap={2}>
        <Group justify="space-between" wrap="nowrap" gap="xs">
          <Text size="sm" fw={message.is_read ? 400 : 600} truncate>
            {message.patient_name || 'Unknown sender'}
          </Text>
          {message.is_opt_out && (
            <Badge color="orange" size="xs" variant="light">
              Opt-out
            </Badge>
          )}
        </Group>
        <Text size="xs" c="dimmed" lineClamp={2}>
          {message.body}
        </Text>
        <Text size="xs" c="dimmed">
          {message.phone} · {dayjs(message.received_at).format('MMM D, h:mm A')}
        </Text>
      </Stack>
    </UnstyledButton>
  )
}

export function InboxMenu() {
  const [opened, { close, toggle }] = useDisclosure()
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const { data: summary } = useAlertSummary()
  const inbox = useInbox({ page: 1 }, opened)

  const unread = summary?.unread_messages ?? 0
  const items = inbox.data?.results ?? []

  return (
    <>
      <Popover opened={opened} onChange={(next) => !next && close()} position="bottom-end" width={380} shadow="md">
        <Popover.Target>
          <Indicator color="red" disabled={unread === 0} label={unread > 99 ? '99+' : unread} size={16}>
            <ActionIcon aria-label={`Inbox: ${unread} unread`} onClick={toggle} size="lg" variant="default">
              <IconMessage size={18} />
            </ActionIcon>
          </Indicator>
        </Popover.Target>
        <Popover.Dropdown p={0}>
          <Group px="sm" py="xs">
            <Text fw={600}>Inbox</Text>
          </Group>
          <Divider />
          <ScrollArea.Autosize mah={420}>
            {inbox.isPending && (
              <Group justify="center" p="md">
                <Loader size="sm" />
              </Group>
            )}
            {inbox.isError && (
              <Text c="red" size="sm" p="sm" role="alert">
                Could not load messages.
              </Text>
            )}
            {inbox.isSuccess && items.length === 0 && (
              <Text c="dimmed" size="sm" p="sm">
                No messages.
              </Text>
            )}
            {items.map((message) => (
              <MessageItem
                key={message.id}
                message={message}
                onOpen={() => {
                  close()
                  setSelectedId(message.id)
                }}
              />
            ))}
          </ScrollArea.Autosize>
          <Divider />
          <Button component={Link} to="/inbox" variant="subtle" fullWidth radius={0} onClick={close}>
            Open inbox
          </Button>
        </Popover.Dropdown>
      </Popover>

      {selectedId !== null && (
        <InboxMessageModal id={selectedId} onClose={() => setSelectedId(null)} />
      )}
    </>
  )
}
