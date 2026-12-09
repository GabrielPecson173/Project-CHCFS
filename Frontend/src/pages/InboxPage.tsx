import {
  Alert,
  Anchor,
  Badge,
  Button,
  Group,
  Loader,
  Pagination,
  SegmentedControl,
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
import { InboxMessageModal } from '../features/notifications/InboxMessageModal'
import { useInbox } from '../features/notifications/queries'
import { useAppSelector } from '../hooks/redux'
import { getErrorMessage } from '../utils/errors'

// Must match PAGE_SIZE in Backend settings.
const PAGE_SIZE = 20

type View = 'all' | 'unread'

const VIEW_OPTIONS: { value: View; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'unread', label: 'Unread' },
]

const isView = (value: string | null): value is View =>
  VIEW_OPTIONS.some((option) => option.value === value)

export function InboxPage() {
  const user = useAppSelector(selectUser)
  const [searchParams, setSearchParams] = useSearchParams()
  const viewParam = searchParams.get('view')
  const view: View = isView(viewParam) ? viewParam : 'all'
  const [search, setSearch] = useState('')
  const [debouncedSearch] = useDebouncedValue(search.trim(), 300)
  const [page, setPage] = useState(1)
  const [selectedId, setSelectedId] = useState<number | null>(null)

  const { data, error, isPending, isError, isPlaceholderData, refetch } = useInbox({
    page,
    unread: view === 'unread' ? true : undefined,
    search: debouncedSearch || undefined,
  })

  const showCenter = user?.role === 'system_admin'
  const totalPages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  return (
    <Stack>
      <Title order={2}>Inbox</Title>

      <Group align="center">
        <SegmentedControl
          data={VIEW_OPTIONS}
          onChange={(value) => {
            setSearchParams(value === 'all' ? {} : { view: value }, { replace: true })
            setPage(1)
          }}
          value={view}
        />
        <TextInput
          aria-label="Search messages"
          onChange={(event) => {
            setSearch(event.currentTarget.value)
            setPage(1)
          }}
          placeholder="Search name, number, text"
          value={search}
        />
      </Group>

      {isPending && <Loader aria-label="Loading inbox" />}

      {isError && (
        <Alert color="red" title="Could not load inbox">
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
                  <Table.Th>From</Table.Th>
                  <Table.Th>Message</Table.Th>
                  {showCenter && <Table.Th>Health center</Table.Th>}
                  <Table.Th>Received</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.count === 0 && (
                  <Table.Tr>
                    <Table.Td colSpan={showCenter ? 5 : 4}>
                      <Text c="dimmed">
                        {view === 'unread' ? 'No unread messages.' : 'No messages.'}
                      </Text>
                    </Table.Td>
                  </Table.Tr>
                )}
                {data.results.map((message) => (
                  <Table.Tr key={message.id}>
                    <Table.Td>
                      {message.patient === null ? (
                        <Text fw={message.is_read ? 400 : 700}>Unknown sender</Text>
                      ) : (
                        <Anchor
                          component={Link}
                          fw={message.is_read ? 400 : 700}
                          to={`/patients/${message.patient}`}
                        >
                          {message.patient_name || 'Patient'}
                        </Anchor>
                      )}
                      <Text c="dimmed" size="xs">
                        {message.phone}
                      </Text>
                    </Table.Td>
                    <Table.Td maw={420}>
                      <Group align="flex-start" gap="xs" wrap="nowrap">
                        <Text fw={message.is_read ? 400 : 700} lineClamp={2} size="sm">
                          {message.body}
                        </Text>
                        {!message.is_read && (
                          <Badge color="blue" variant="light">
                            New
                          </Badge>
                        )}
                        {message.is_opt_out && (
                          <Badge color="orange" variant="light">
                            Opt-out
                          </Badge>
                        )}
                      </Group>
                    </Table.Td>
                    {showCenter && <Table.Td>{message.health_center_name}</Table.Td>}
                    <Table.Td>{dayjs(message.received_at).format('DD MMM YYYY, h:mm A')}</Table.Td>
                    <Table.Td ta="right">
                      <Button
                        onClick={() => setSelectedId(message.id)}
                        size="compact-sm"
                        variant="subtle"
                      >
                        Open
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

      {selectedId !== null && (
        <InboxMessageModal id={selectedId} onClose={() => setSelectedId(null)} />
      )}
    </Stack>
  )
}
