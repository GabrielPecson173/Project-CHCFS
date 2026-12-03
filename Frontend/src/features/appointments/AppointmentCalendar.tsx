import {
  ActionIcon,
  Alert,
  Anchor,
  Badge,
  Button,
  Group,
  Loader,
  Paper,
  SimpleGrid,
  Stack,
  Text,
  Title,
  UnstyledButton,
} from '@mantine/core'
import { IconChevronLeft, IconChevronRight } from '@tabler/icons-react'
import dayjs from 'dayjs'
import { useState } from 'react'
import { Link } from 'react-router'

import type { Appointment } from '../../types/appointment'
import { getErrorMessage } from '../../utils/errors'
import { AppointmentActions } from './AppointmentActions'
import type { Dialog } from './dialog'
import { useAppointmentRange } from './queries'
import { INACTIVE_BACKGROUND, isInactive, STATUS_COLORS, statusText } from './status'

const KEY = 'YYYY-MM-DD'
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
// Chips per day cell before "+N more".
const MAX_CHIPS = 3

interface Props {
  canWrite: boolean
  showCenter: boolean
  onAction: (dialog: Dialog) => void
}

export function AppointmentCalendar({ canWrite, showCenter, onAction }: Props) {
  const today = dayjs().format(KEY)
  const [selected, setSelected] = useState(today)
  const month = dayjs(selected).startOf('month')

  // Whole weeks, Sunday first.
  const start = month.startOf('week')
  const end = month.endOf('month').endOf('week')
  const days = Array.from({ length: end.diff(start, 'day') + 1 }, (_, index) =>
    start.add(index, 'day'),
  )

  // One extra day each side: server and browser time zones may differ.
  const { data, error, isPending, isError, refetch } = useAppointmentRange(
    start.subtract(1, 'day').format(KEY),
    end.add(1, 'day').format(KEY),
  )

  // Map.groupBy needs ES2024. tsconfig targets ES2023.
  const byDay = new Map<string, Appointment[]>()
  for (const item of data ?? []) {
    const key = dayjs(item.scheduled_at).format(KEY)
    const bucket = byDay.get(key)
    if (bucket) bucket.push(item)
    else byDay.set(key, [item])
  }
  const selectedItems = byDay.get(selected) ?? []

  function shiftMonth(amount: number) {
    setSelected(month.add(amount, 'month').format(KEY))
  }

  return (
    <Stack>
      <Group justify="space-between">
        <Group gap="xs">
          <ActionIcon aria-label="Previous month" onClick={() => shiftMonth(-1)} variant="default">
            <IconChevronLeft size={16} />
          </ActionIcon>
          <ActionIcon aria-label="Next month" onClick={() => shiftMonth(1)} variant="default">
            <IconChevronRight size={16} />
          </ActionIcon>
          <Title order={4}>{month.format('MMMM YYYY')}</Title>
          {isPending && <Loader aria-label="Loading appointments" size="sm" />}
        </Group>
        <Button onClick={() => setSelected(today)} size="compact-sm" variant="default">
          Today
        </Button>
      </Group>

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

      <SimpleGrid cols={7} spacing={4} verticalSpacing={4}>
        {WEEKDAYS.map((weekday) => (
          <Text c="dimmed" key={weekday} size="xs" ta="center">
            {weekday}
          </Text>
        ))}
        {days.map((day) => {
          const key = day.format(KEY)
          const items = byDay.get(key) ?? []
          const isSelected = key === selected

          return (
            <UnstyledButton
              aria-label={`${day.format('D MMMM YYYY')}, ${items.length} appointments`}
              aria-pressed={isSelected}
              key={key}
              onClick={() => setSelected(key)}
              style={{ display: 'flex', minWidth: 0 }}
            >
              <Paper
                mih={{ base: 56, sm: 104 }}
                opacity={day.isSame(month, 'month') ? 1 : 0.45}
                p={4}
                style={{
                  flex: 1,
                  minWidth: 0,
                  borderColor: isSelected ? 'var(--mantine-primary-color-filled)' : undefined,
                }}
                withBorder
              >
                <Stack gap={2}>
                  <Text fw={key === today ? 700 : 400} size="sm" td={key === today ? 'underline' : undefined}>
                    {day.date()}
                  </Text>
                  <Stack gap={2} visibleFrom="sm">
                    {items.slice(0, MAX_CHIPS).map((item) => (
                      <Badge
                        color={STATUS_COLORS[item.status]}
                        fullWidth
                        key={item.id}
                        radius="sm"
                        size="sm"
                        td={isInactive(item.status) ? 'line-through' : undefined}
                        tt="none"
                        variant="light"
                      >
                        {dayjs(item.scheduled_at).format('h:mm A')} {item.patient.full_name}
                      </Badge>
                    ))}
                    {items.length > MAX_CHIPS && (
                      <Text c="dimmed" size="xs">
                        +{items.length - MAX_CHIPS} more
                      </Text>
                    )}
                  </Stack>
                  {items.length > 0 && (
                    <Badge circle hiddenFrom="sm" size="sm">
                      {items.length}
                    </Badge>
                  )}
                </Stack>
              </Paper>
            </UnstyledButton>
          )
        })}
      </SimpleGrid>

      <Group justify="space-between">
        <Title order={5}>{dayjs(selected).format('dddd, DD MMM YYYY')}</Title>
        {canWrite && selected >= today && (
          <Button onClick={() => onAction({ kind: 'create', date: selected })} size="compact-sm">
            Book on this day
          </Button>
        )}
      </Group>

      {data && selectedItems.length === 0 && <Text c="dimmed">No appointments.</Text>}

      {selectedItems.map((item) => (
        <Paper
          bg={isInactive(item.status) ? INACTIVE_BACKGROUND : undefined}
          c={isInactive(item.status) ? 'gray.6' : undefined}
          key={item.id}
          p="sm"
          withBorder
        >
          <Group align="flex-start" justify="space-between">
            <Stack gap={2}>
              <Group gap="xs">
                <Text fw={500}>{dayjs(item.scheduled_at).format('h:mm A')}</Text>
                <Anchor component={Link} to={`/patients/${item.patient.id}`}>
                  {item.patient.full_name}
                </Anchor>
                <Badge color={STATUS_COLORS[item.status]} variant="light">
                  {statusText(item.status)}
                </Badge>
              </Group>
              <Text size="sm">
                {item.appointment_type.name} · {item.appointment_type.duration_minutes} min
                {showCenter && ` · ${item.health_center.name}`}
              </Text>
              {item.appointment_type.instructions && (
                <Text c="dimmed" size="sm" style={{ whiteSpace: 'pre-line' }}>
                  {item.appointment_type.instructions}
                </Text>
              )}
              {item.notes && <Text size="sm">Notes: {item.notes}</Text>}
            </Stack>
            {canWrite && <AppointmentActions appointment={item} onAction={onAction} />}
          </Group>
        </Paper>
      ))}
    </Stack>
  )
}
