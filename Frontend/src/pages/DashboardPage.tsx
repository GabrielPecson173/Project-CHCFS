import { Stack, Text, Title } from '@mantine/core'

import { useAppSelector } from '../hooks/redux'
import { selectUser } from '../features/auth/authSlice'

export function DashboardPage() {
  const user = useAppSelector(selectUser)

  return (
    <Stack>
      <Title order={2}>Dashboard</Title>
      <Text>Welcome, {user?.first_name || user?.username}.</Text>
      <Text c="dimmed">Patients and follow-ups come in a later phase.</Text>
    </Stack>
  )
}
