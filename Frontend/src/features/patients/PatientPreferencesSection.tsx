import { Alert, Badge, Button, Group, Loader, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import dayjs from 'dayjs'
import { useState } from 'react'

import {
  CHANNEL_LABELS,
  CONSENT_LABELS,
  LANGUAGE_LABELS,
  type ConsentStatus,
} from '../../types/patient'
import { getErrorMessage } from '../../utils/errors'
import { PatientPreferencesModal } from './PatientPreferencesModal'
import { usePatientPreferences } from './queries'

interface Props {
  patientId: number
  canWrite: boolean
}

const CONSENT_COLORS: Record<ConsentStatus, string> = {
  pending: 'yellow',
  granted: 'green',
  declined: 'red',
}

export function PatientPreferencesSection({ patientId, canWrite }: Props) {
  const { data, error, isPending, isError, refetch } = usePatientPreferences(patientId)
  const [editing, setEditing] = useState(false)

  return (
    <Paper withBorder p="md">
      <Stack gap="sm">
        <Group justify="space-between">
          <Title order={4}>Communication</Title>
          {canWrite && data && (
            <Button size="xs" variant="default" onClick={() => setEditing(true)}>
              Edit
            </Button>
          )}
        </Group>

        {isPending && <Loader size="sm" aria-label="Loading preferences" />}

        {isError && (
          <Alert color="red" title="Could not load preferences">
            <Stack gap="xs" align="flex-start">
              <Text size="sm">{getErrorMessage(error)}</Text>
              <Button size="xs" variant="default" onClick={() => void refetch()}>
                Retry
              </Button>
            </Stack>
          </Alert>
        )}

        {data && (
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <div>
              <Text size="xs" c="dimmed">
                Consent
              </Text>
              <Badge color={CONSENT_COLORS[data.consent_status]} variant="light">
                {CONSENT_LABELS[data.consent_status]}
              </Badge>
              {data.consent_recorded_at && (
                <Text size="xs" c="dimmed">
                  {dayjs(data.consent_recorded_at).format('DD MMM YYYY, h:mm A')}
                  {data.consent_recorded_by_name ? ` · ${data.consent_recorded_by_name}` : ''}
                </Text>
              )}
            </div>
            <div>
              <Text size="xs" c="dimmed">
                Preferred channel
              </Text>
              <Text>{CHANNEL_LABELS[data.preferred_channel]}</Text>
            </div>
            <div>
              <Text size="xs" c="dimmed">
                Message language
              </Text>
              <Text>{LANGUAGE_LABELS[data.language]}</Text>
            </div>
          </SimpleGrid>
        )}
      </Stack>

      {editing && data && (
        <PatientPreferencesModal
          patientId={patientId}
          preference={data}
          onClose={() => setEditing(false)}
        />
      )}
    </Paper>
  )
}
