import { Alert, Button, Group, Modal, Stack, Text } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'

import type { Account } from '../../types/account'
import { getErrorMessage } from '../../utils/errors'
import { useDeactivateAccount, useReactivateAccount } from './queries'
import { getAccountName } from './utils'

export type AccountStatusMode = 'deactivate' | 'reactivate'

interface Props {
  account: Account
  mode: AccountStatusMode
  onClose: () => void
}

/** Render only while open. */
export function AccountStatusModal({ account, mode, onClose }: Props) {
  const deactivate = useDeactivateAccount()
  const reactivate = useReactivateAccount()
  const [error, setError] = useState<string | null>(null)

  const isDeactivate = mode === 'deactivate'
  const mutation = isDeactivate ? deactivate : reactivate
  const name = getAccountName(account)

  async function handleConfirm() {
    setError(null)
    try {
      await mutation.mutateAsync(account.id)
    } catch (caught) {
      setError(getErrorMessage(caught))
      return
    }
    notifications.show({
      color: 'green',
      message: isDeactivate ? `${name} deactivated.` : `${name} reactivated.`,
    })
    onClose()
  }

  return (
    <Modal
      closeOnClickOutside={!mutation.isPending}
      closeOnEscape={!mutation.isPending}
      onClose={onClose}
      opened
      title={isDeactivate ? 'Deactivate account' : 'Reactivate account'}
      withCloseButton={!mutation.isPending}
    >
      <Stack>
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        {isDeactivate ? (
          <>
            <Text>
              Deactivate <b>{name}</b>? They are signed out and cannot log in.
            </Text>
            <Text c="dimmed" size="sm">
              Their records are kept. Follow-ups assigned to them are not reassigned
              automatically.
            </Text>
          </>
        ) : (
          <Text>
            Reactivate <b>{name}</b>? They can log in again with their current password.
          </Text>
        )}
        <Group justify="flex-end">
          <Button disabled={mutation.isPending} onClick={onClose} variant="default">
            Cancel
          </Button>
          <Button
            color={isDeactivate ? 'red' : undefined}
            loading={mutation.isPending}
            onClick={() => void handleConfirm()}
          >
            {isDeactivate ? 'Deactivate' : 'Reactivate'}
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
