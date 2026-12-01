import {
  Alert,
  Button,
  Center,
  Paper,
  PasswordInput,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useActionState } from 'react'

import { useAppDispatch } from '../hooks/redux'
import { login } from '../features/auth/authSlice'

interface FormState {
  identifier: string
  error: string | null
}

export function LoginPage() {
  const dispatch = useAppDispatch()

  const [state, formAction, isPending] = useActionState(
    async (_previous: FormState, formData: FormData): Promise<FormState> => {
      const identifier = String(formData.get('identifier') ?? '').trim()
      const password = String(formData.get('password') ?? '')

      const result = await dispatch(login({ identifier, password }))
      const error = login.rejected.match(result)
        ? String(result.payload ?? 'Login failed.')
        : null

      return { identifier, error }
    },
    { identifier: '', error: null },
  )

  return (
    <Center mih="100dvh" p="md">
      <Paper withBorder shadow="sm" p="xl" w="100%" maw={400}>
        <Stack>
          <div>
            <Title order={1} size="h2">
              CHCFS
            </Title>
            <Text c="dimmed" size="sm">
              Community Health Center Follow-Up System
            </Text>
          </div>

          {state.error && (
            <Alert color="red" role="alert">
              {state.error}
            </Alert>
          )}

          <form action={formAction}>
            <Stack>
              <TextInput
                label="Username or email"
                name="identifier"
                defaultValue={state.identifier}
                autoComplete="username"
                required
                autoFocus
              />
              <PasswordInput
                label="Password"
                name="password"
                autoComplete="current-password"
                required
              />
              <Button type="submit" loading={isPending} fullWidth>
                Sign in
              </Button>
            </Stack>
          </form>
        </Stack>
      </Paper>
    </Center>
  )
}
