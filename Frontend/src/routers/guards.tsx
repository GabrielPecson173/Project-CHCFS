import { Button, Center, Loader, Stack, Text } from '@mantine/core'
import { Navigate, Outlet, useLocation } from 'react-router'

import { useAppDispatch, useAppSelector } from '../hooks/redux'
import { fetchSession, selectAuthStatus } from '../features/auth/authSlice'

function SessionPending({ unavailable }: { unavailable: boolean }) {
  const dispatch = useAppDispatch()

  return (
    <Center mih="100dvh">
      {unavailable ? (
        <Stack align="center">
          <Text>Cannot reach the server.</Text>
          <Button onClick={() => void dispatch(fetchSession())}>Retry</Button>
        </Stack>
      ) : (
        <Loader aria-label="Checking session" />
      )}
    </Center>
  )
}

export function RequireAuth() {
  const status = useAppSelector(selectAuthStatus)
  const { pathname, search, hash } = useLocation()

  if (status === 'authenticated') return <Outlet />
  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: pathname + search + hash }} />
  }
  return <SessionPending unavailable={status === 'unavailable'} />
}

export function GuestOnly() {
  const status = useAppSelector(selectAuthStatus)
  const state = useLocation().state as { from?: string } | null

  if (status === 'anonymous') return <Outlet />
  if (status === 'authenticated') return <Navigate to={state?.from ?? '/'} replace />
  return <SessionPending unavailable={status === 'unavailable'} />
}
