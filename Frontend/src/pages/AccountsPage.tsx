import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Group,
  Loader,
  Menu,
  Pagination,
  SegmentedControl,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import dayjs from 'dayjs'
import { useState } from 'react'

import { AccountFormModal } from '../features/accounts/AccountFormModal'
import { AccountStatusModal, type AccountStatusMode } from '../features/accounts/AccountStatusModal'
import { useAccounts, useHealthCenters } from '../features/accounts/queries'
import { ResetPasswordModal } from '../features/accounts/ResetPasswordModal'
import { getAccountName } from '../features/accounts/utils'
import { selectUser } from '../features/auth/authSlice'
import { useAppSelector } from '../hooks/redux'
import type { Account } from '../types/account'
import { ROLE_LABELS, type Role } from '../types/auth'
import { getErrorMessage } from '../utils/errors'

// Must match PAGE_SIZE in Backend settings.
const PAGE_SIZE = 20

type StatusFilter = 'all' | 'active' | 'inactive'

const STATUS_OPTIONS: { value: StatusFilter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'active', label: 'Active' },
  { value: 'inactive', label: 'Inactive' },
]

const STATUS_PARAMS: Record<StatusFilter, boolean | undefined> = {
  all: undefined,
  active: true,
  inactive: false,
}

const ROLE_OPTIONS = (Object.keys(ROLE_LABELS) as Role[]).map((role) => ({
  value: role,
  label: ROLE_LABELS[role],
}))

const COLUMN_COUNT = 7

type RowAction =
  | { kind: 'status'; mode: AccountStatusMode; account: Account }
  | { kind: 'reset'; account: Account }

export function AccountsPage() {
  const [search, setSearch] = useState('')
  const [role, setRole] = useState<Role | null>(null)
  const [centerId, setCenterId] = useState<string | null>(null)
  const [status, setStatus] = useState<StatusFilter>('all')
  const [page, setPage] = useState(1)
  // `account: null` means create.
  const [formTarget, setFormTarget] = useState<{ account: Account | null } | null>(null)
  const [rowAction, setRowAction] = useState<RowAction | null>(null)
  const [debouncedSearch] = useDebouncedValue(search, 300)
  const currentUser = useAppSelector(selectUser)

  const centers = useHealthCenters()
  const { data, error, isPending, isError, isPlaceholderData, refetch } = useAccounts({
    page,
    roles: role ? [role] : undefined,
    healthCenter: centerId ? Number(centerId) : undefined,
    isActive: STATUS_PARAMS[status],
    search: debouncedSearch,
  })

  const centerOptions = (centers.data ?? []).map((center) => ({
    value: String(center.id),
    label: center.is_active ? center.name : `${center.name} (inactive)`,
  }))
  const totalPages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Accounts</Title>
        <Button onClick={() => setFormTarget({ account: null })}>New account</Button>
      </Group>

      <Group align="flex-end">
        <TextInput
          label="Search"
          onChange={(event) => {
            setSearch(event.currentTarget.value)
            setPage(1)
          }}
          placeholder="Name, username or email"
          value={search}
        />
        <Select
          clearable
          data={ROLE_OPTIONS}
          label="Role"
          onChange={(value) => {
            setRole(ROLE_OPTIONS.find((option) => option.value === value)?.value ?? null)
            setPage(1)
          }}
          placeholder="All roles"
          value={role}
        />
        <Select
          clearable
          data={centerOptions}
          error={centers.isError ? 'Could not load health centers' : undefined}
          label="Health center"
          onChange={(value) => {
            setCenterId(value)
            setPage(1)
          }}
          placeholder="All centers"
          searchable
          value={centerId}
        />
        <SegmentedControl
          data={STATUS_OPTIONS}
          onChange={(value) => {
            setStatus(value as StatusFilter)
            setPage(1)
          }}
          value={status}
        />
      </Group>

      {isPending && <Loader aria-label="Loading accounts" />}

      {isError && (
        <Alert color="red" title="Could not load accounts">
          <Stack align="flex-start" gap="xs">
            <Text size="sm">{getErrorMessage(error)}</Text>
            <Button onClick={() => void refetch()} size="xs" variant="default">
              Retry
            </Button>
          </Stack>
        </Alert>
      )}

      {data && (
        <Stack opacity={isPlaceholderData ? 0.6 : 1}>
          <Table.ScrollContainer minWidth={900}>
            <Table highlightOnHover verticalSpacing="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Name</Table.Th>
                  <Table.Th>Email</Table.Th>
                  <Table.Th>Role</Table.Th>
                  <Table.Th>Health center</Table.Th>
                  <Table.Th>Status</Table.Th>
                  <Table.Th>Last login</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.count === 0 && (
                  <Table.Tr>
                    <Table.Td colSpan={COLUMN_COUNT}>
                      <Text c="dimmed">No accounts match.</Text>
                    </Table.Td>
                  </Table.Tr>
                )}
                {data.results.map((account) => {
                  const fullName = getAccountName(account)
                  // System admin rows are immutable. Self-deactivate and self-reset are blocked by the backend.
                  const isProtected = account.role === 'system_admin'
                  const isSelf = account.id === currentUser?.id
                  return (
                    <Table.Tr key={account.id}>
                      <Table.Td>
                        {fullName}
                        <Text c="dimmed" size="xs">
                          {account.username}
                        </Text>
                      </Table.Td>
                      <Table.Td>{account.email}</Table.Td>
                      <Table.Td>
                        <Badge variant="light">{ROLE_LABELS[account.role]}</Badge>
                      </Table.Td>
                      <Table.Td>
                        {account.health_center?.name ?? <Text c="dimmed">None</Text>}
                      </Table.Td>
                      <Table.Td>
                        <Badge color={account.is_active ? 'green' : 'gray'} variant="light">
                          {account.is_active ? 'Active' : 'Inactive'}
                        </Badge>
                      </Table.Td>
                      <Table.Td>
                        {account.last_login ? (
                          dayjs(account.last_login).format('DD MMM YYYY, h:mm A')
                        ) : (
                          <Text c="dimmed">Never</Text>
                        )}
                      </Table.Td>
                      <Table.Td ta="right">
                        {!isProtected && (
                          <Menu position="bottom-end" withinPortal>
                            <Menu.Target>
                              <ActionIcon
                                aria-label={`Actions for ${fullName}`}
                                color="gray"
                                variant="subtle"
                              >
                                ⋯
                              </ActionIcon>
                            </Menu.Target>
                            <Menu.Dropdown>
                              <Menu.Item onClick={() => setFormTarget({ account })}>Edit</Menu.Item>
                              {!isSelf && (
                                <>
                                  <Menu.Item
                                    onClick={() => setRowAction({ kind: 'reset', account })}
                                  >
                                    Reset password
                                  </Menu.Item>
                                  <Menu.Divider />
                                  {account.is_active ? (
                                    <Menu.Item
                                      color="red"
                                      onClick={() =>
                                        setRowAction({ kind: 'status', mode: 'deactivate', account })
                                      }
                                    >
                                      Deactivate
                                    </Menu.Item>
                                  ) : (
                                    <Menu.Item
                                      onClick={() =>
                                        setRowAction({ kind: 'status', mode: 'reactivate', account })
                                      }
                                    >
                                      Reactivate
                                    </Menu.Item>
                                  )}
                                </>
                              )}
                            </Menu.Dropdown>
                          </Menu>
                        )}
                      </Table.Td>
                    </Table.Tr>
                  )
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>

          <Group justify="space-between">
            <Text c="dimmed" size="sm">
              {data.count} {data.count === 1 ? 'account' : 'accounts'}
            </Text>
            {totalPages > 1 && <Pagination onChange={setPage} total={totalPages} value={page} />}
          </Group>
        </Stack>
      )}

      {formTarget && (
        <AccountFormModal account={formTarget.account} onClose={() => setFormTarget(null)} />
      )}

      {rowAction?.kind === 'status' && (
        <AccountStatusModal
          account={rowAction.account}
          mode={rowAction.mode}
          onClose={() => setRowAction(null)}
        />
      )}

      {rowAction?.kind === 'reset' && (
        <ResetPasswordModal account={rowAction.account} onClose={() => setRowAction(null)} />
      )}
    </Stack>
  )
}
