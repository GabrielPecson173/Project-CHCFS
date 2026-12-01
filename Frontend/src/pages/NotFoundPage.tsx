import { Button, Center, Stack, Title } from '@mantine/core'
import { Link } from 'react-router'

export function NotFoundPage() {
  return (
    <Center mih="100dvh">
      <Stack align="center">
        <Title order={2}>404: Page not found</Title>
        <Button component={Link} to="/">
          Go to dashboard
        </Button>
      </Stack>
    </Center>
  )
}
