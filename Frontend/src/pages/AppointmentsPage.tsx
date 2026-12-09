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
  Tooltip,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import dayjs from 'dayjs'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { AppointmentActions } from '../features/appointments/AppointmentActions'
import { AppointmentCalendar } from '../features/appointments/AppointmentCalendar'
import { AppointmentFormModal } from '../features/appointments/AppointmentFormModal'
import { AppointmentTypesModal } from '../features/appointments/AppointmentTypesModal'
import { FilterHeader, SortHeader } from '../features/appointments/ColumnHeaders'
import type { Dialog } from '../features/appointments/dialog'
import { useAppointments, useAppointmentTypes } from '../features/appointments/queries'
import { RescheduleModal } from '../features/appointments/RescheduleModal'
import { CreateFollowUpModal } from '../features/followUps/CreateFollowUpModal'
import {
  INACTIVE_BACKGROUND,
  isInactive,
  STATUS_COLORS,
  statusText,
} from '../features/appointments/status'
import { StatusModal } from '../features/appointments/StatusModal'
import { selectUser } from '../features/auth/authSlice'
import { useAppSelector } from '../hooks/redux'
import {
  STATUS_LABELS,
  type AppointmentOrdering,
  type AppointmentStatus,
} from '../types/appointment'
import { getErrorMessage } from '../utils/errors'
import { canWriteAppointments } from '../utils/permissions'

// Must match PAGE_SIZE in Backend settings.
const PAGE_SIZE = 20

const DEFAULT_ORDERING: AppointmentOrdering = '-scheduled_at'

const STATUS_OPTIONS = (Object.keys(STATUS_LABELS) as AppointmentStatus[]).map((value) => ({
  value,
  label: statusText(value),
}))

export function AppointmentsPage() {
  const user = useAppSelector(selectUser)
  const [searchParams, setSearchParams] = useSearchParams()
  const view: 'list' | 'calendar' = searchParams.get('view') === 'calendar' ? 'calendar' : 'list'
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [statuses, setStatuses] = useState<string[]>([])
  const [typeIds, setTypeIds] = useState<string[]>([])
  const [ordering, setOrdering] = useState(DEFAULT_ORDERING)
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [debouncedSearch] = useDebouncedValue(search, 300)
  const [dialog, setDialog] = useState<Dialog | null>(null)
  const close = () => setDialog(null)

  const rangeError = dateFrom && dateTo && dateFrom > dateTo
  const { data, error, isPending, isError, isPlaceholderData, refetch } = useAppointments({
    page,
    statuses: statuses as AppointmentStatus[],
    types: typeIds.map(Number),
    ordering,
    dateFrom,
    dateTo: rangeError ? '' : dateTo,
    search: debouncedSearch,
  })

  const types = useAppointmentTypes(true)

  const canWrite = canWriteAppointments(user?.role)
  const showCenter = user?.role === 'system_admin'
  const totalPages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  const hasChanges =
    Boolean(search || dateFrom || dateTo || statuses.length || typeIds.length) ||
    ordering !== DEFAULT_ORDERING

  function reset() {
    setSearch('')
    setDateFrom('')
    setDateTo('')
    setStatuses([])
    setTypeIds([])
    setOrdering(DEFAULT_ORDERING)
    setPage(1)
  }

  const typeOptions = (types.data ?? []).map((type) => ({
    value: String(type.id),
    label: showCenter ? `${type.name} (${type.health_center.name})` : type.name,
  }))

  function filter<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value)
      setPage(1)
    }
  }

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Appointments</Title>
        {canWrite && (
          <Group gap="xs">
            <Button onClick={() => setDialog({ kind: 'types' })} variant="default">
              Types
            </Button>
            <Button onClick={() => setDialog({ kind: 'create' })}>New appointment</Button>
          </Group>
        )}
      </Group>

      <SegmentedControl
        data={[
          { value: 'list', label: 'List' },
          { value: 'calendar', label: 'Calendar' },
        ]}
        onChange={(value) =>
          setSearchParams(value === 'calendar' ? { view: 'calendar' } : {}, { replace: true })
        }
        value={view}
        w="fit-content"
      />

      {view === 'calendar' && (
        <AppointmentCalendar canWrite={canWrite} onAction={setDialog} showCenter={showCenter} />
      )}

      {view === 'list' && (
        <>
          <Group align="flex-start">
            <TextInput
              label="Search"
              maxLength={100}
              onChange={(event) => filter(setSearch)(event.currentTarget.value)}
              placeholder="Patient name or number"
              value={search}
            />
            <TextInput
              label="From"
              onChange={(event) => filter(setDateFrom)(event.currentTarget.value)}
              type="date"
              value={dateFrom}
            />
            <TextInput
              error={rangeError ? 'Before start date' : undefined}
              label="To"
              onChange={(event) => filter(setDateTo)(event.currentTarget.value)}
              type="date"
              value={dateTo}
            />
            {hasChanges && (
              <Button mt={24} onClick={reset} variant="subtle">
                Reset
              </Button>
            )}
          </Group>

          {isPending && <Loader aria-label="Loading appointments" />}

          {isError && (
            <Alert color="red" title="Could not load appointments">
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
              <Table.ScrollContainer minWidth={880}>
                <Table highlightOnHover verticalSpacing="sm">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>
                        <SortHeader
                          cycle={['-scheduled_at', 'scheduled_at']}
                          fallback={DEFAULT_ORDERING}
                          hints={{ '-scheduled_at': 'Newest first', scheduled_at: 'Oldest first' }}
                          label="Appointment date"
                          onChange={filter(setOrdering)}
                          ordering={ordering}
                        />
                      </Table.Th>
                      <Table.Th>
                        <SortHeader
                          cycle={['-created_at', 'created_at']}
                          fallback={DEFAULT_ORDERING}
                          hints={{ '-created_at': 'Newest first', created_at: 'Oldest first' }}
                          label="Booked on"
                          onChange={filter(setOrdering)}
                          ordering={ordering}
                        />
                      </Table.Th>
                      <Table.Th>
                        <SortHeader
                          cycle={['patient', '-patient']}
                          fallback={DEFAULT_ORDERING}
                          hints={{ patient: 'A to Z', '-patient': 'Z to A' }}
                          label="Patient"
                          onChange={filter(setOrdering)}
                          ordering={ordering}
                        />
                      </Table.Th>
                      <Table.Th>
                        <FilterHeader
                          label="Type"
                          onChange={filter(setTypeIds)}
                          options={typeOptions}
                          selected={typeIds}
                        />
                      </Table.Th>
                      {showCenter && <Table.Th>Health center</Table.Th>}
                      <Table.Th>
                        <FilterHeader
                          label="Status"
                          onChange={filter(setStatuses)}
                          options={STATUS_OPTIONS}
                          selected={statuses}
                        />
                      </Table.Th>
                      {canWrite && <Table.Th />}
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {data.count === 0 && (
                      <Table.Tr>
                        <Table.Td colSpan={7}>
                          <Text c="dimmed">No appointments found.</Text>
                        </Table.Td>
                      </Table.Tr>
                    )}
                    {data.results.map((appointment) => {
                      const { instructions, name } = appointment.appointment_type

                      const inactive = isInactive(appointment.status)

                      return (
                        <Table.Tr
                          bg={inactive ? INACTIVE_BACKGROUND : undefined}
                          c={inactive ? 'gray.6' : undefined}
                          key={appointment.id}
                        >
                          <Table.Td td={inactive ? 'line-through' : undefined}>
                            {dayjs(appointment.scheduled_at).format('DD MMM YYYY, h:mm A')}
                          </Table.Td>
                          <Table.Td>
                            {dayjs(appointment.created_at).format('DD MMM YYYY, h:mm A')}
                            {appointment.rescheduled_from !== null && (
                              <Text c="dimmed" size="xs">
                                New date (rescheduled)
                              </Text>
                            )}
                          </Table.Td>
                          <Table.Td>
                            <Anchor
                              c={inactive ? 'gray.6' : undefined}
                              component={Link}
                              to={`/patients/${appointment.patient.id}`}
                            >
                              {appointment.patient.full_name}
                            </Anchor>
                          </Table.Td>
                          <Table.Td>
                            <Tooltip
                              disabled={!instructions}
                              events={{ hover: true, focus: true, touch: true }}
                              label={instructions}
                              multiline
                              w={280}
                            >
                              <Text size="sm" span tabIndex={instructions ? 0 : undefined}>
                                {name}
                                {instructions && ' ⓘ'}
                              </Text>
                            </Tooltip>
                          </Table.Td>
                          {showCenter && <Table.Td>{appointment.health_center.name}</Table.Td>}
                          <Table.Td>
                            <Badge color={STATUS_COLORS[appointment.status]} variant="light">
                              {statusText(appointment.status)}
                            </Badge>
                          </Table.Td>
                          {canWrite && (
                            <Table.Td ta="right">
                              <AppointmentActions appointment={appointment} onAction={setDialog} />
                            </Table.Td>
                          )}
                        </Table.Tr>
                      )
                    })}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>

              <Group justify="space-between">
                <Text c="dimmed" size="sm">
                  {data.count} {data.count === 1 ? 'appointment' : 'appointments'}
                </Text>
                {totalPages > 1 && <Pagination onChange={setPage} total={totalPages} value={page} />}
              </Group>
            </Stack>
          )}
        </>
      )}

      {dialog?.kind === 'create' && (
        <AppointmentFormModal appointment={null} defaultDate={dialog.date} onClose={close} />
      )}
      {dialog?.kind === 'edit' && (
        <AppointmentFormModal appointment={dialog.appointment} onClose={close} />
      )}
      {dialog?.kind === 'types' && <AppointmentTypesModal onClose={close} />}
      {dialog?.kind === 'reschedule' && (
        <RescheduleModal appointment={dialog.appointment} onClose={close} />
      )}
      {dialog?.kind === 'status' && (
        <StatusModal appointment={dialog.appointment} onClose={close} status={dialog.status} />
      )}
      {dialog?.kind === 'follow-up' && (
        <CreateFollowUpModal appointment={dialog.appointment} onClose={close} />
      )}
    </Stack>
  )
}
