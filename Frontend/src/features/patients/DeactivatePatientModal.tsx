import { Alert, Button, Group, Modal, Stack, Text } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'

import type { Patient } from '../../types/patient'
import { getErrorMessage } from '../../utils/errors'
import { useDeactivatePatient } from './queries'

interface Props {
  patient: Patient
  onClose: () => void
}

/** Render only while open. */
export function DeactivatePatientModal({ patient, onClose }: Props) {
  const deactivate = useDeactivatePatient()
  const [error, setError] = useState<string | null>(null)

  async function handleConfirm() {
    setError(null)
    try {
      await deactivate.mutateAsync(patient.id)
    } catch (caught) {
      setError(getErrorMessage(caught))
      return
    }
    notifications.show({ color: 'green', message: 'Patient deactivated.' })
    onClose()
  }

  return (
    <Modal opened onClose={onClose} title="Deactivate patient">
      <Stack>
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        <Text>
          Deactivate {patient.patient_number} {patient.full_name}? The record is kept and
          the number is never reused.
        </Text>
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose} disabled={deactivate.isPending}>
            Cancel
          </Button>
          <Button
            color="red"
            loading={deactivate.isPending}
            onClick={() => void handleConfirm()}
          >
            Deactivate
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}