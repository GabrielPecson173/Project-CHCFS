import { Alert, Button, Group, Modal, PasswordInput, Stack, Text } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'

import type { Account } from '../../types/account'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'
import { useResetAccountPassword } from './queries'
import { getAccountName } from './utils'

interface Props {
  account: Account
  onClose: () => void
}

interface FormValues {
  password: string
  confirm_password: string
}

function ResetPasswordForm({ account, onClose }: Props) {
  const reset = useResetAccountPassword()
  const [formError, setFormError] = useState<string | null>(null)

  const form = useForm<FormValues>({
    initialValues: { password: '', confirm_password: '' },
    validate: {
      password: (value) => (value ? null : 'Required'),
      confirm_password: (value, values) =>
        value === values.password ? null : 'Passwords do not match',
    },
  })

  async function handleSubmit(values: FormValues) {
    setFormError(null)
    try {
      // Sent as typed. Never logged or stored beyond form state.
      await reset.mutateAsync({ id: account.id, password: values.password })
    } catch (error) {
      const known = Object.fromEntries(
        Object.entries(getFieldErrors(error)).filter(([field]) => field === 'password'),
      )
      if (Object.keys(known).length > 0) form.setErrors(known)
      else setFormError(getErrorMessage(error))
      return
    }
    notifications.show({
      color: 'green',
      message: `Password reset for ${getAccountName(account)}.`,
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
        <Text size="sm">
          Set a new temporary password for <b>{getAccountName(account)}</b>. Their other
          sessions are signed out.
        </Text>
        <PasswordInput
          autoComplete="new-password"
          data-autofocus
          description="Share it with the user in person or by a secure channel. It is not shown again."
          label="New temporary password"
          required
          {...form.getInputProps('password')}
        />
        <PasswordInput
          autoComplete="new-password"
          label="Confirm password"
          required
          {...form.getInputProps('confirm_password')}
        />
        <Group justify="flex-end">
          <Button disabled={reset.isPending} onClick={onClose} variant="default">
            Cancel
          </Button>
          <Button loading={reset.isPending} type="submit">
            Reset password
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** Render only while open. Form state, including passwords, is dropped on unmount. */
export function ResetPasswordModal(props: Props) {
  return (
    <Modal onClose={props.onClose} opened title="Reset password">
      <ResetPasswordForm {...props} />
    </Modal>
  )
}
