import {
  Alert,
  Anchor,
  Badge,
  Button,
  Group,
  Loader,
  Pagination,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import dayjs from 'dayjs'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { selectUser } from '../features/auth/authSlice'
import { NotificationModal } from '../features/notifications/NotificationModal'
import { useNotificationList } from '../features/notifications/queries'
import { useAppSelector } from '../hooks/redux'
import {
  KIND_LABELS,
  STATUS_LABELS,
  type NotificationStatus,
  type OutboundNotification,
} from '../types/notification'
import type { PreferredChannel } from '../types/patient'
import { getErrorMessage } from '../utils/errors'
import { canManageNotifications } from '../utils/permissions'

// Must match PAGE_SIZE in Backend settings.
const PAGE_SIZE = 20

const STATUS_COLORS: Record<NotificationStatus, string> = {
  queued: 'gray',
  sending: 'blue',
  sent: 'cyan',
  delivered: 'green',
  failed: 'red',
  cancelled: 'dark',
}

const STATUS_OPTIONS = Object.entries(STATUS_LABELS).map(([value, label]) => ({ value, label }))

const CHANNEL_OPTIONS = [
  { value: 'sms', label: 'SMS' },
  { value: 'email', label: 'Email' },
]

const isStatus = (value: string | null): value is NotificationStatus =>
  value !== null && Object.hasOwn(STATUS_LABELS, value)

export function NotificationsPage() {
  const user = useAppSelector(selectUser)
  const [searchParams, setSearchParams] = useSearchParams()
  const statusParam = searchParams.get('status')
  const status = isStatus(statusParam) ? statusParam : undefined
  const [channel, setChannel] = useState<PreferredChannel | null>(null)
  const [search, setSearch] = useState('')
  const [debouncedSearch] = useDebouncedValue(search.trim(), 300)
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<OutboundNotification | null>(null)

  const { data, error, isPending, isError, isPlaceholderData, refetch } = useNotificationList({
    page,
    status,
    channel: channel ?? undefined,
    search: debouncedSearch || undefined,
  })

  const showCenter = user?.role === 'system_admin'
  const totalPages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  return (
    <Stack>
      <Title order={2}>Notifications</Title>

      <Group>
        <TextInput
          aria-label="Search recipient"
          onChange={(event) => {
            setSearch(event.currentTarget.value)
            setPage(1)
          }}
          placeholder="Search name or contact"
          value={search}
        />
        <Select
          aria-label="Status"
          clearable
          data={STATUS_OPTIONS}
          onChange={(value) => {
            setSearchParams(value ? { status: value } : {}, { replace: true })
            setPage(1)
          }}
          placeholder="All statuses"
          value={status ?? null}
        />
        <Select
          aria-label="Channel"
          clearable
          data={CHANNEL_OPTIONS}
          onChange={(value) => {
            setChannel(value as PreferredChannel | null)
            setPage(1)
          }}
          placeholder="All channels"
          value={channel}
        />
      </Group>

      {isPending && <Loader aria-label="Loading notifications" />}

      {isError && (
        <Alert color="red" title="Could not load notifications">
          <Stack align="flex-start" gap="xs">
            <Text size="sm">{getErrorMessage(error)}</Text>
            <Button onClick={() => void refetch()} size="xs" variant="default">
              Retry
            </Button>
          </Stack>
        </Alert>
      )}

      {data && (
        <Stack opacity={isPlaceholderData ? 0.6 : 1}>
          <Table.ScrollContainer minWidth={760}>
            <Table highlightOnHover verticalSpacing="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Recipient</Table.Th>
                  <Table.Th>Message</Table.Th>
                  <Table.Th>Channel</Table.Th>
                  <Table.Th>Status</Table.Th>
                  {showCenter && <Table.Th>Health center</Table.Th>}
                  <Table.Th>Created</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.count === 0 && (
                  <Table.Tr>
                    <Table.Td colSpan={showCenter ? 7 : 6}>
                      <Text c="dimmed">No notifications.</Text>
                    </Table.Td>
                  </Table.Tr>
                )}
                {data.results.map((item) => (
                  <Table.Tr key={item.id}>
                    <Table.Td>
                      <Anchor component={Link} to={`/patients/${item.patient}`}>
                        {item.recipient_name || 'Patient'}
                      </Anchor>
                      <Text c="dimmed" size="xs">
                        {item.recipient}
                      </Text>
                    </Table.Td>
                    <Table.Td>{KIND_LABELS[item.kind]}</Table.Td>
                    <Table.Td>{item.channel === 'sms' ? 'SMS' : 'Email'}</Table.Td>
                    <Table.Td>
                      <Badge color={STATUS_COLORS[item.status]} variant="light">
                        {STATUS_LABELS[item.status]}
                      </Badge>
                    </Table.Td>
                    {showCenter && <Table.Td>{item.health_center_name}</Table.Td>}
                    <Table.Td>{dayjs(item.created_at).format('DD MMM YYYY, h:mm A')}</Table.Td>
                    <Table.Td ta="right">
                      <Button onClick={() => setSelected(item)} size="compact-sm" variant="subtle">
                        Details
                      </Button>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>

          <Group justify="space-between">
            <Text c="dimmed" size="sm">
              {data.count} {data.count === 1 ? 'message' : 'messages'}
            </Text>
            {totalPages > 1 && <Pagination onChange={setPage} total={totalPages} value={page} />}
          </Group>
        </Stack>
      )}

      {selected && (
        <NotificationModal
          canManage={canManageNotifications(user?.role)}
          notification={selected}
          onClose={() => setSelected(null)}
        />
      )}
    </Stack>
  )
}
