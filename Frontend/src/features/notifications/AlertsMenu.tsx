import { ActionIcon, Badge, Indicator, Menu } from '@mantine/core'
import { IconBell } from '@tabler/icons-react'
import { Link } from 'react-router'

import { useAlertSummary } from './queries'

export function AlertsMenu() {
  const { data, isError } = useAlertSummary()

  const alerts = [
    { label: 'Overdue follow-ups', count: data?.overdue_follow_ups ?? 0, to: '/follow-ups?view=overdue' },
    { label: 'Escalated follow-ups', count: data?.escalated_follow_ups ?? 0, to: '/follow-ups?view=escalated' },
    { label: 'Failed messages (7 days)', count: data?.failed_notifications ?? 0, to: '/notifications?status=failed' },
  ].filter((alert) => alert.count > 0)

  const total = alerts.reduce((sum, alert) => sum + alert.count, 0)

  return (
    <Menu position="bottom-end" width={260}>
      <Menu.Target>
        <Indicator color="red" disabled={total === 0} label={total > 99 ? '99+' : total} size={16}>
          <ActionIcon aria-label={`Alerts: ${total}`} size="lg" variant="default">
            <IconBell size={18} />
          </ActionIcon>
        </Indicator>
      </Menu.Target>
      <Menu.Dropdown>
        {alerts.length === 0 && (
          <Menu.Label>{isError ? 'Could not load alerts.' : 'No alerts.'}</Menu.Label>
        )}
        {alerts.map((alert) => (
          <Menu.Item
            component={Link}
            key={alert.to}
            rightSection={<Badge color="red">{alert.count}</Badge>}
            to={alert.to}
          >
            {alert.label}
          </Menu.Item>
        ))}
      </Menu.Dropdown>
    </Menu>
  )
}
