import { Alert, Button, Group, Modal, PasswordInput, Select, Stack, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'

import {
  MANAGEABLE_ROLES,
  type Account,
  type AccountUpdate,
  type ManageableRole,
} from '../../types/account'
import { ROLE_LABELS } from '../../types/auth'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'
import { useCreateAccount, useHealthCenters, useUpdateAccount } from './queries'

interface FormValues {
  first_name: string
  last_name: string
  username: string
  email: string
  role: string | null
  health_center: string | null
  password: string
  confirm_password: string
}

interface Props {
  /** null to create. System admin accounts are never edited here. */
  account: Account | null
  onClose: () => void
}

const ROLE_OPTIONS = MANAGEABLE_ROLES.map((role) => ({
  value: role,
  label: ROLE_LABELS[role],
}))

const USERNAME_PATTERN = /^[A-Za-z0-9._-]+$/
const EMAIL_PATTERN = /^\S+@\S+$/

function toManageableRole(value: string | null): ManageableRole | null {
  return MANAGEABLE_ROLES.find((role) => role === value) ?? null
}

function AccountForm({ account, onClose }: Props) {
  const create = useCreateAccount()
  const update = useUpdateAccount()
  const centers = useHealthCenters(account === null)
  const [formError, setFormError] = useState<string | null>(null)
  const isSaving = create.isPending || update.isPending

  const form = useForm<FormValues>({
    initialValues: {
      first_name: account?.first_name ?? '',
      last_name: account?.last_name ?? '',
      username: account?.username ?? '',
      email: account?.email ?? '',
      role: account?.role ?? null,
      health_center: account?.health_center ? String(account.health_center.id) : null,
      password: '',
      confirm_password: '',
    },
    validate: {
      first_name: (value) => (value.trim() ? null : 'Required'),
      last_name: (value) => (value.trim() ? null : 'Required'),
      username: (value) => {
        if (account) return null
        const username = value.trim()
        if (!username) return 'Required'
        return USERNAME_PATTERN.test(username)
          ? null
          : 'Letters, numbers, dots, underscores and hyphens only'
      },
      email: (value) => {
        const email = value.trim()
        if (!email) return 'Required'
        return EMAIL_PATTERN.test(email) ? null : 'Enter a valid email'
      },
      role: (value) => (toManageableRole(value) ? null : 'Required'),
      health_center: (value) => (account || value ? null : 'Required'),
      password: (value) => (account || value ? null : 'Required'),
      confirm_password: (value, values) =>
        account || value === values.password ? null : 'Passwords do not match',
    },
  })

  const centerOptions = (centers.data ?? [])
    .filter((center) => center.is_active)
    .map((center) => ({ value: String(center.id), label: center.name }))

  async function handleSubmit(values: FormValues) {
    setFormError(null)
    const role = toManageableRole(values.role)
    if (!role) return

    try {
      if (account) {
        const payload: AccountUpdate = {}
        const firstName = values.first_name.trim()
        const lastName = values.last_name.trim()
        const email = values.email.trim()
        if (firstName !== account.first_name) payload.first_name = firstName
        if (lastName !== account.last_name) payload.last_name = lastName
        if (email !== account.email) payload.email = email
        if (role !== account.role) payload.role = role

        if (Object.keys(payload).length > 0) {
          await update.mutateAsync({ id: account.id, payload })
        }
      } else {
        await create.mutateAsync({
          first_name: values.first_name.trim(),
          last_name: values.last_name.trim(),
          username: values.username.trim(),
          email: values.email.trim(),
          role,
          health_center: Number(values.health_center),
          // Sent as typed. The server never echoes it back.
          password: values.password,
        })
      }
    } catch (error) {
      const known = Object.fromEntries(
        Object.entries(getFieldErrors(error)).filter(([field]) => field in values),
      )
      if (Object.keys(known).length > 0) form.setErrors(known)
      else setFormError(getErrorMessage(error))
      return
    }
    notifications.show({
      color: 'green',
      message: account ? 'Account updated.' : 'Account created.',
    })
    onClose()
  }

  return (
    <form onSubmit={form.onSubmit((values) => void handleSubmit(values))}>
      <Stack>
        {formError && (
          <Alert color="red" role="alert">
            {formError}
          </Alert>
        )}
        {centers.isError && <Alert color="red">{getErrorMessage(centers.error)}</Alert>}

        <Group grow align="flex-start">
          <TextInput
            data-autofocus
            label="First name"
            required
            {...form.getInputProps('first_name')}
          />
          <TextInput label="Last name" required {...form.getInputProps('last_name')} />
        </Group>
        <TextInput
          autoComplete="off"
          disabled={account !== null}
          label="Username"
          required={account === null}
          {...form.getInputProps('username')}
        />
        <TextInput
          autoComplete="off"
          label="Email"
          required
          type="email"
          {...form.getInputProps('email')}
        />
        <Select
          allowDeselect={false}
          data={ROLE_OPTIONS}
          label="Role"
          required
          {...form.getInputProps('role')}
        />
        {account ? (
          <TextInput
            description="Cannot be changed after creation."
            disabled
            label="Health center"
            value={account.health_center?.name ?? ''}
          />
        ) : (
          <Select
            allowDeselect={false}
            data={centerOptions}
            label="Health center"
            nothingFoundMessage={centers.isPending ? 'Loading…' : 'No active health centers'}
            required
            searchable
            {...form.getInputProps('health_center')}
          />
        )}

        {!account && (
          <>
            <PasswordInput
              autoComplete="new-password"
              description="Temporary. Share it with the user in person or by a secure channel. It is not shown again."
              label="Temporary password"
              required
              {...form.getInputProps('password')}
            />
            <PasswordInput
              autoComplete="new-password"
              label="Confirm password"
              required
              {...form.getInputProps('confirm_password')}
            />
          </>
        )}

        <Group justify="flex-end">
          <Button disabled={isSaving} onClick={onClose} variant="default">
            Cancel
          </Button>
          <Button loading={isSaving} type="submit">
            {account ? 'Save changes' : 'Create account'}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** Render only while open. Pass account=null to create. */
export function AccountFormModal(props: Props) {
  return (
    <Modal
      onClose={props.onClose}
      opened
      title={props.account ? 'Edit account' : 'New account'}
    >
      <AccountForm {...props} />
    </Modal>
  )
}
