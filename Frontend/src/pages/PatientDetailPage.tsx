import {
  Alert,
  Anchor,
  Badge,
  Button,
  Group,
  Loader,
  Paper,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import dayjs from 'dayjs'
import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'

import { ManualMessageModal } from '../features/notifications/ManualMessageModal'
import { DeactivatePatientModal } from '../features/patients/DeactivatePatientModal'
import { PatientFormModal } from '../features/patients/PatientFormModal'
import { PatientPreferencesSection } from '../features/patients/PatientPreferencesSection'
import { useAppSelector } from '../hooks/redux'
import { selectUser } from '../features/auth/authSlice'
import { getPatient } from '../services/patients'
import { getErrorMessage } from '../utils/errors'
import { canWritePatients } from '../utils/permissions'

/** System admin has no center, so cannot message patients. Backend enforces. */
const canMessage = (role: string | undefined) => role !== undefined && role !== 'system_admin'
/** Backend: URGENT_OVERRIDE_ROLES. */
const canOverrideWindow = (role: string | undefined) =>
  role === 'health_center_admin' || role === 'nurse_midwife'

function isNotFound(error: unknown): boolean {
  return isAxiosError(error) && error.response?.status === 404
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text>{children || '—'}</Text>
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Paper withBorder p="md">
      <Stack gap="sm">
        <Title order={4}>{title}</Title>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>{children}</SimpleGrid>
      </Stack>
    </Paper>
  )
}

const formatDate = (value: string) => dayjs(value).format('DD MMM YYYY')
const formatDateTime = (value: string) => dayjs(value).format('DD MMM YYYY, h:mm A')

export function PatientDetailPage() {
  const { patientId } = useParams()
  const user = useAppSelector(selectUser)
  const [editing, setEditing] = useState(false)
  const [deactivating, setDeactivating] = useState(false)
  const [messaging, setMessaging] = useState(false)

  const id = Number(patientId)
  const validId = Number.isInteger(id) && id > 0

  const {
    data: patient,
    error,
    isPending,
    isError,
    refetch,
  } = useQuery({
    queryKey: ['patients', 'detail', id],
    queryFn: ({ signal }) => getPatient(id, signal),
    enabled: validId,
    retry: (count, err) => !isNotFound(err) && count < 2,
  })

  const canWrite = canWritePatients(user?.role)
  const showCenter = user?.role === 'system_admin'

  const back = (
    <Anchor component={Link} to="/patients" size="sm">
      ← Back to patients
    </Anchor>
  )

  if (!validId || (isError && isNotFound(error))) {
    return (
      <Stack align="flex-start">
        {back}
        <Alert color="red" title="Patient not found">
          This patient does not exist or you do not have access.
        </Alert>
      </Stack>
    )
  }

  if (isPending) return <Loader aria-label="Loading patient" />

  if (isError) {
    return (
      <Stack align="flex-start">
        {back}
        <Alert color="red" title="Could not load patient">
          <Stack gap="xs" align="flex-start">
            <Text size="sm">{getErrorMessage(error)}</Text>
            <Button size="xs" variant="default" onClick={() => void refetch()}>
              Retry
            </Button>
          </Stack>
        </Alert>
      </Stack>
    )
  }

  const address = [patient.address_line, patient.purok_sitio, patient.barangay]
    .filter(Boolean)
    .join(', ')

  return (
    <Stack>
      {back}

      <Group justify="space-between" align="flex-start">
        <div>
          <Group gap="sm">
            <Title order={2}>{patient.full_name}</Title>
            <Badge color={patient.is_active ? 'green' : 'gray'} variant="light">
              {patient.is_active ? 'Active' : 'Inactive'}
            </Badge>
          </Group>
          <Text c="dimmed">Patient no. {patient.patient_number}</Text>
        </div>
        {(canWrite || (patient.is_active && canMessage(user?.role))) && (
          <Group gap="xs">
            {patient.is_active && canMessage(user?.role) && (
              <Button onClick={() => setMessaging(true)}>Send message</Button>
            )}
            {canWrite && (
              <Button variant="default" onClick={() => setEditing(true)}>
                Edit
              </Button>
            )}
            {canWrite && patient.is_active && (
              <Button variant="light" color="red" onClick={() => setDeactivating(true)}>
                Deactivate
              </Button>
            )}
          </Group>
        )}
      </Group>

      <Section title="Personal">
        <Field label="Birth date">{formatDate(patient.date_of_birth)}</Field>
        <Field label="Sex">
          {patient.sex ? patient.sex.charAt(0).toUpperCase() + patient.sex.slice(1) : ''}
        </Field>
      </Section>

      <Section title="Contact">
        <Field label="Contact number">{patient.contact_number}</Field>
        <Field label="Email">{patient.email}</Field>
        <Field label="Address">{address}</Field>
      </Section>

      <PatientPreferencesSection patientId={patient.id} canWrite={canWrite && patient.is_active} />

      <Section title="Emergency contact">
        <Field label="Name">{patient.emergency_contact_name}</Field>
        <Field label="Phone">{patient.emergency_contact_phone}</Field>
      </Section>

      <Section title="Record">
        {showCenter && <Field label="Health center">{patient.health_center.name}</Field>}
        <Field label="Registered">{formatDateTime(patient.created_at)}</Field>
        <Field label="Last updated">{formatDateTime(patient.updated_at)}</Field>
        {patient.deactivated_at && (
          <Field label="Deactivated">{formatDateTime(patient.deactivated_at)}</Field>
        )}
      </Section>

      {messaging && (
        <ManualMessageModal
          canOverride={canOverrideWindow(user?.role)}
          onClose={() => setMessaging(false)}
          patient={patient}
        />
      )}
      {editing && <PatientFormModal patient={patient} onClose={() => setEditing(false)} />}
      {deactivating && (
        <DeactivatePatientModal patient={patient} onClose={() => setDeactivating(false)} />
      )}
    </Stack>
  )
}