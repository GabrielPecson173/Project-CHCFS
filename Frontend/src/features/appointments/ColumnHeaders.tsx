import {
  Badge,
  Button,
  Checkbox,
  Group,
  Popover,
  ScrollArea,
  Stack,
  Text,
  UnstyledButton,
} from '@mantine/core'
import {
  IconArrowDown,
  IconArrowsSort,
  IconArrowUp,
  IconChevronDown,
} from '@tabler/icons-react'

import type { AppointmentOrdering } from '../../types/appointment'

interface SortHeaderProps {
  label: string
  ordering: AppointmentOrdering
  /** Orderings this column steps through, in click order. */
  cycle: readonly AppointmentOrdering[]
  /** Applied after the last step. */
  fallback: AppointmentOrdering
  /** Shown next to the label for each step. */
  hints: Partial<Record<AppointmentOrdering, string>>
  onChange: (ordering: AppointmentOrdering) => void
}

export function SortHeader(props: SortHeaderProps) {
  const { label, ordering, cycle, fallback, hints, onChange } = props
  const hint = hints[ordering]
  // Not in this column: indexOf is -1, so start at the first step.
  const next = cycle[cycle.indexOf(ordering) + 1] ?? fallback
  const Icon = !hint ? IconArrowsSort : ordering.startsWith('-') ? IconArrowDown : IconArrowUp

  return (
    <UnstyledButton onClick={() => onChange(next)}>
      <Group gap={4} wrap="nowrap">
        <Text fw={700} size="sm">
          {label}
        </Text>
        <Icon aria-hidden size={14} />
      </Group>
      <Text c="dimmed" mih={18} size="xs">
        {hint}
      </Text>
    </UnstyledButton>
  )
}

interface FilterHeaderProps {
  label: string
  options: { value: string; label: string }[]
  selected: string[]
  onChange: (selected: string[]) => void
}

export function FilterHeader({ label, options, selected, onChange }: FilterHeaderProps) {
  return (
    <Popover position="bottom-start" shadow="md" trapFocus width={240}>
      <Popover.Target>
        <UnstyledButton>
          <Group gap={4} wrap="nowrap">
            <Text fw={700} size="sm">
              {label}
            </Text>
            <IconChevronDown aria-hidden size={14} />
            {selected.length > 0 && (
              <Badge circle size="sm">
                {selected.length}
              </Badge>
            )}
          </Group>
          <Text c="dimmed" mih={18} size="xs">
            {selected.length > 0 && 'Filtered'}
          </Text>
        </UnstyledButton>
      </Popover.Target>
      <Popover.Dropdown>
        <Stack gap="xs">
          {/* Fixed max height. Long lists scroll. */}
          <ScrollArea.Autosize mah={200} type="auto">
            <Checkbox.Group onChange={onChange} value={selected}>
              <Stack gap="xs" p={2}>
                {options.map((option) => (
                  <Checkbox key={option.value} label={option.label} value={option.value} />
                ))}
                {options.length === 0 && (
                  <Text c="dimmed" size="sm">
                    Nothing to filter.
                  </Text>
                )}
              </Stack>
            </Checkbox.Group>
          </ScrollArea.Autosize>
          <Button
            disabled={selected.length === 0}
            onClick={() => onChange([])}
            size="compact-sm"
            variant="default"
          >
            Clear
          </Button>
        </Stack>
      </Popover.Dropdown>
    </Popover>
  )
}
