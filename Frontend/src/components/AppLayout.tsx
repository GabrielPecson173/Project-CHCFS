import { AppShell, Burger, Button, Group, NavLink, Text } from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import { useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'

import { useAppDispatch, useAppSelector } from '../hooks/redux'
import { queryClient } from '../lib/queryClient'
import { logout, selectUser } from '../features/auth/authSlice'
import { AlertsMenu } from '../features/notifications/AlertsMenu'
import { InboxMenu } from '../features/notifications/InboxMenu'
import { ROLE_LABELS } from '../types/auth'
import { canManageAccounts, canManageSettings } from '../utils/permissions'

export function AppLayout() {
  const [opened, { toggle, close }] = useDisclosure()
  const [isLoggingOut, setIsLoggingOut] = useState(false)
  const [logoutError, setLogoutError] = useState<string | null>(null)
  const user = useAppSelector(selectUser)
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const { pathname, search } = useLocation()
  const calendarView = pathname.startsWith('/appointments') && new URLSearchParams(search).get('view') === 'calendar'

  async function handleLogout() {
    setIsLoggingOut(true)
    setLogoutError(null)
    const result = await dispatch(logout())

    if (logout.rejected.match(result)) {
      setLogoutError(String(result.payload ?? 'Logout failed.'))
      setIsLoggingOut(false)
      return
    }
    // Never show one user's cached data to the next.
    queryClient.clear()
    // Drops the saved "from" path so the next user starts at the dashboard.
    await navigate('/login', { replace: true })
  }

  if (!user) return null

  const fullName = `${user.first_name} ${user.last_name}`.trim() || user.username

  return (
    <AppShell
      header={{ height: 60 }}
      navbar={{ width: 240, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group wrap="nowrap">
            <Burger
              opened={opened}
              onClick={toggle}
              hiddenFrom="sm"
              size="sm"
              aria-label="Toggle navigation"
            />
            <Text fw={700}>CHCFS</Text>
          </Group>
          <Group wrap="nowrap">
            {logoutError && (
              <Text c="red" size="sm" role="alert">
                {logoutError}
              </Text>
            )}
            <InboxMenu />
            <AlertsMenu />
            <div>
              <Text size="sm" fw={500} ta="right" visibleFrom="xs">
                {fullName}
              </Text>
              <Text size="xs" c="dimmed" ta="right" visibleFrom="xs">
                {[ROLE_LABELS[user.role], user.health_center?.name]
                  .filter(Boolean)
                  .join(' · ')}
              </Text>
            </div>
            <Button
              variant="default"
              loading={isLoggingOut}
              onClick={() => void handleLogout()}
            >
              Log out
            </Button>
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="sm">
        <NavLink
          component={Link}
          to="/"
          label="Dashboard"
          active={pathname === '/'}
          onClick={close}
        />
        <NavLink
          component={Link}
          to="/patients"
          label="Patients"
          active={pathname.startsWith('/patients')}
          onClick={close}
        />
        <NavLink
          component={Link}
          to="/appointments"
          label="Appointments"
          active={pathname.startsWith('/appointments') && !calendarView}
          onClick={close}
        />
        <NavLink
          component={Link}
          to="/appointments?view=calendar"
          label="Calendar"
          active={calendarView}
          onClick={close}
        />
        <NavLink
          component={Link}
          to="/follow-ups"
          label="Follow-ups"
          active={pathname.startsWith('/follow-ups')}
          onClick={close}
        />
        {canManageAccounts(user.role) && (
          <NavLink
            component={Link}
            to="/accounts"
            label="Accounts"
            active={pathname.startsWith('/accounts')}
            onClick={close}
          />
        )}
        {canManageSettings(user.role) && (
          <NavLink
            component={Link}
            to="/settings"
            label="Settings"
            active={pathname.startsWith('/settings')}
            onClick={close}
          />
        )}
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  )
}