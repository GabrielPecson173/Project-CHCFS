import { Badge, Group } from '@mantine/core'
import dayjs from 'dayjs'

import type { FollowUp } from '../../types/followUp'

function overdueDays(followUp: FollowUp): number {
  return Math.max(1, dayjs().diff(dayjs(followUp.appointment.scheduled_at), 'day'))
}

export function FollowUpFlags({ followUp }: { followUp: FollowUp }) {
  return (
    <Group gap={4}>
      {!followUp.is_open && (
        <Badge color="gray" variant="light">
          Closed
        </Badge>
      )}
      {followUp.is_overdue && (
        <Badge color="red" variant="light">
          Overdue {overdueDays(followUp)}d
        </Badge>
      )}
      {followUp.has_active_escalation && (
        <Badge color="orange" variant="light">
          Escalated
        </Badge>
      )}
      {followUp.is_open && !followUp.is_overdue && !followUp.has_active_escalation && (
        <Badge color="blue" variant="light">
          Open
        </Badge>
      )}
    </Group>
  )
}
