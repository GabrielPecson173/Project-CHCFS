import { Anchor, Loader, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { selectUser } from '../features/auth/authSlice'
import { useFollowUps } from '../features/followUps/queries'
import { useAppSelector } from '../hooks/redux'
import type { FollowUpListParams } from '../types/followUp'

function CountCard(props: {
  title: string
  to: string
  params: FollowUpListParams
  alertColor: string
}) {
  const { data, isPending, isError } = useFollowUps(props.params)

  let value: ReactNode
  if (isPending) value = <Loader size="sm" aria-label={`Loading ${props.title}`} />
  else if (isError) value = <Text c="dimmed">Unavailable</Text>
  else
    value = (
      <Text c={data.count > 0 ? props.alertColor : undefined} fw={700} size="xl">
        {data.count}
      </Text>
    )

  return (
    <Paper withBorder p="md">
      <Stack gap="xs">
        <Text c="dimmed" size="sm">
          {props.title}
        </Text>
        {value}
        <Anchor component={Link} size="sm" to={props.to}>
          View
        </Anchor>
      </Stack>
    </Paper>
  )
}

export function DashboardPage() {
  const user = useAppSelector(selectUser)

  return (
    <Stack>
      <Title order={2}>Dashboard</Title>
      <Text>Welcome, {user?.first_name || user?.username}.</Text>

      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <CountCard
          alertColor="red"
          params={{ overdue: true }}
          title="Overdue follow-ups"
          to="/follow-ups?view=overdue"
        />
        <CountCard
          alertColor="orange"
          params={{ escalated: true }}
          title="Escalated follow-ups"
          to="/follow-ups?view=escalated"
        />
      </SimpleGrid>
    </Stack>
  )
}
