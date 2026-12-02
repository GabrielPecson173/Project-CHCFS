import {
  Alert,
  Anchor,
  Badge,
  Button,
  Group,
  Loader,
  Pagination,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import dayjs from 'dayjs'
import { useState } from 'react'
import { Link } from 'react-router'

import { DeactivatePatientModal } from '../features/patients/DeactivatePatientModal'
import { PatientFormModal } from '../features/patients/PatientFormModal'
import { usePatients } from '../features/patients/queries'
import { useAppSelector } from '../hooks/redux'
import { selectUser } from '../features/auth/authSlice'
import type { Patient } from '../types/patient'
import { getErrorMessage } from '../utils/errors'
import { canWritePatients } from '../utils/permissions'

// Must match PAGE_SIZE in Backend settings.
const PAGE_SIZE = 20

export function PatientsPage() {
  const user = useAppSelector(selectUser)
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [includeInactive, setIncludeInactive] = useState(false)
  const [debouncedSearch] = useDebouncedValue(search, 300)
  // 'new' = create form. Patient = edit form. null = closed.
  const [formTarget, setFormTarget] = useState<Patient | 'new' | null>(null)
  const [deactivateTarget, setDeactivateTarget] = useState<Patient | null>(null)

  const { data, error, isPending, isError, isPlaceholderData, refetch } = usePatients({
    page,
    includeInactive,
    search: debouncedSearch,
  })

  const showCenter = user?.role === 'system_admin'
  const canWrite = canWritePatients(user?.role)
  const totalPages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Patients</Title>
        {canWrite && <Button onClick={() => setFormTarget('new')}>Add patient</Button>}
      </Group>

      <Group align="flex-end">
        <TextInput
          label="Search"
          placeholder="Name, number, birth date (YYYY-MM-DD), phone, or email"
          value={search}
          onChange={(event) => {
            setSearch(event.currentTarget.value)
            setPage(1)
          }}
          maxLength={100}
          w={{ base: '100%', sm: 420 }}
        />
        <Switch
          label="Show inactive"
          checked={includeInactive}
          onChange={(event) => {
            setIncludeInactive(event.currentTarget.checked)
            setPage(1)
          }}
          pb={6}
        />
      </Group>

      {isPending && <Loader aria-label="Loading patients" />}

      {isError && (
        <Alert color="red" title="Could not load patients">
          <Stack gap="xs" align="flex-start">
            <Text size="sm">{getErrorMessage(error)}</Text>
            <Button size="xs" variant="default" onClick={() => void refetch()}>
              Retry
            </Button>
          </Stack>
        </Alert>
      )}

      {data && data.count === 0 && (
        <Text c="dimmed">
          {debouncedSearch.trim() ? 'No patients match your search.' : 'No patients yet.'}
        </Text>
      )}

      {data && data.count > 0 && (
        <Stack opacity={isPlaceholderData ? 0.6 : 1}>
          <Table.ScrollContainer minWidth={640}>
            <Table highlightOnHover verticalSpacing="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>No.</Table.Th>
                  <Table.Th>Name</Table.Th>
                  <Table.Th>Birth date</Table.Th>
                  <Table.Th>Contact</Table.Th>
                  {showCenter && <Table.Th>Health center</Table.Th>}
                  <Table.Th>Status</Table.Th>
                  {canWrite && <Table.Th />}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.results.map((patient) => (
                  <Table.Tr key={patient.id}>
                    <Table.Td>{patient.patient_number}</Table.Td>
                    <Table.Td>
                      <Anchor component={Link} to={`/patients/${patient.id}`}>
                        {patient.full_name}
                      </Anchor>
                    </Table.Td>
                    <Table.Td>{dayjs(patient.date_of_birth).format('DD MMM YYYY')}</Table.Td>
                    <Table.Td>{patient.contact_number || patient.email}</Table.Td>
                    {showCenter && <Table.Td>{patient.health_center.name}</Table.Td>}
                    <Table.Td>
                      <Badge color={patient.is_active ? 'green' : 'gray'} variant="light">
                        {patient.is_active ? 'Active' : 'Inactive'}
                      </Badge>
                    </Table.Td>
                    {canWrite && (
                      <Table.Td>
                        <Group gap="xs" justify="flex-end" wrap="nowrap">
                          <Button
                            size="compact-sm"
                            variant="default"
                            onClick={() => setFormTarget(patient)}
                          >
                            Edit
                          </Button>
                          {patient.is_active && (
                            <Button
                              size="compact-sm"
                              variant="light"
                              color="red"
                              onClick={() => setDeactivateTarget(patient)}
                            >
                              Deactivate
                            </Button>
                          )}
                        </Group>
                      </Table.Td>
                    )}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>

          <Group justify="space-between">
            <Text size="sm" c="dimmed">
              {data.count} {data.count === 1 ? 'patient' : 'patients'}
            </Text>
            {totalPages > 1 && (
              <Pagination total={totalPages} value={page} onChange={setPage} />
            )}
          </Group>
        </Stack>
      )}

      {formTarget !== null && (
        <PatientFormModal
          patient={formTarget === 'new' ? null : formTarget}
          onClose={() => setFormTarget(null)}
        />
      )}
      {deactivateTarget && (
        <DeactivatePatientModal
          patient={deactivateTarget}
          onClose={() => setDeactivateTarget(null)}
        />
      )}
    </Stack>
  )
}