import {
  Alert,
  Anchor,
  Badge,
  Button,
  Checkbox,
  Group,
  Loader,
  Pagination,
  SegmentedControl,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core'
import dayjs from 'dayjs'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { STATUS_COLORS, statusText } from '../features/appointments/status'
import { selectUser } from '../features/auth/authSlice'
import { FollowUpFlags } from '../features/followUps/FollowUpFlags'
import { useFollowUps } from '../features/followUps/queries'
import { useAppSelector } from '../hooks/redux'
import { MAX_CONTACT_ATTEMPTS, type FollowUpListParams } from '../types/followUp'
import { getErrorMessage } from '../utils/errors'

// Must match PAGE_SIZE in Backend settings.
const PAGE_SIZE = 20

type View = 'overdue' | 'escalated' | 'open' | 'closed'

const VIEW_OPTIONS: { value: View; label: string }[] = [
  { value: 'overdue', label: 'Overdue' },
  { value: 'escalated', label: 'Escalated' },
  { value: 'open', label: 'All open' },
  { value: 'closed', label: 'Closed' },
]

const VIEW_PARAMS: Record<View, FollowUpListParams> = {
  overdue: { overdue: true },
  escalated: { escalated: true },
  open: { isOpen: true },
  closed: { isOpen: false },
}

const EMPTY_TEXT: Record<View, string> = {
  overdue: 'No overdue follow-ups.',
  escalated: 'No escalated follow-ups.',
  open: 'No open follow-ups.',
  closed: 'No closed follow-ups.',
}

function isView(value: string | null): value is View {
  return VIEW_OPTIONS.some((option) => option.value === value)
}

export function FollowUpsPage() {
  const user = useAppSelector(selectUser)
  const [searchParams, setSearchParams] = useSearchParams()
  const viewParam = searchParams.get('view')
  const view: View = isView(viewParam) ? viewParam : 'overdue'
  const [mineOnly, setMineOnly] = useState(false)
  const [page, setPage] = useState(1)
  const [pageView, setPageView] = useState(view)

  if (pageView !== view) {
    setPageView(view)
    setPage(1)
  }

  const { data, error, isPending, isError, isPlaceholderData, refetch } = useFollowUps({
    ...VIEW_PARAMS[view],
    assignedTo: mineOnly && user ? user.id : undefined,
    page,
  })

  const showCenter = user?.role === 'system_admin'
  const showMine = user !== null && user.role !== 'bhw'
  const totalPages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1
  const columnCount = showCenter ? 8 : 7

  return (
    <Stack>
      <Title order={2}>Follow-ups</Title>

      <Group align="center">
        <SegmentedControl
          data={VIEW_OPTIONS}
          onChange={(value) => {
            setSearchParams({ view: value }, { replace: true })
            setPage(1)
          }}
          value={view}
        />
        {showMine && (
          <Checkbox
            checked={mineOnly}
            label="Assigned to me"
            onChange={(event) => {
              setMineOnly(event.currentTarget.checked)
              setPage(1)
            }}
          />
        )}
      </Group>

      {isPending && <Loader aria-label="Loading follow-ups" />}

      {isError && (
        <Alert color="red" title="Could not load follow-ups">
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
          <Table.ScrollContainer minWidth={820}>
            <Table highlightOnHover verticalSpacing="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Patient</Table.Th>
                  <Table.Th>Appointment</Table.Th>
                  <Table.Th>Status</Table.Th>
                  <Table.Th>Assigned to</Table.Th>
                  <Table.Th>Attempts</Table.Th>
                  {showCenter && <Table.Th>Health center</Table.Th>}
                  <Table.Th>Flags</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.count === 0 && (
                  <Table.Tr>
                    <Table.Td colSpan={columnCount}>
                      <Text c="dimmed">{EMPTY_TEXT[view]}</Text>
                    </Table.Td>
                  </Table.Tr>
                )}
                {data.results.map((followUp) => (
                  <Table.Tr key={followUp.id}>
                    <Table.Td>
                      <Anchor component={Link} to={`/patients/${followUp.patient.id}`}>
                        {followUp.patient.full_name}
                      </Anchor>
                      <Text c="dimmed" size="xs">
                        {followUp.patient.patient_number}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      {dayjs(followUp.appointment.scheduled_at).format('DD MMM YYYY, h:mm A')}
                      <Text c="dimmed" size="xs">
                        {followUp.appointment.appointment_type.name}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      <Badge color={STATUS_COLORS[followUp.appointment.status]} variant="light">
                        {statusText(followUp.appointment.status)}
                      </Badge>
                    </Table.Td>
                    <Table.Td>
                      {followUp.assigned_to?.full_name ?? <Text c="dimmed">Unassigned</Text>}
                    </Table.Td>
                    <Table.Td>
                      {followUp.attempt_count}/{MAX_CONTACT_ATTEMPTS}
                    </Table.Td>
                    {showCenter && <Table.Td>{followUp.health_center.name}</Table.Td>}
                    <Table.Td>
                      <FollowUpFlags followUp={followUp} />
                    </Table.Td>
                    <Table.Td ta="right">
                      <Anchor component={Link} size="sm" to={`/follow-ups/${followUp.id}`}>
                        Details
                      </Anchor>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>

          <Group justify="space-between">
            <Text c="dimmed" size="sm">
              {data.count} {data.count === 1 ? 'follow-up' : 'follow-ups'}
            </Text>
            {totalPages > 1 && <Pagination onChange={setPage} total={totalPages} value={page} />}
          </Group>
        </Stack>
      )}
    </Stack>
  )
}
