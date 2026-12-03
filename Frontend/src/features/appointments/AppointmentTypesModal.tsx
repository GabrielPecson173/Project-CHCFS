import {
  Alert,
  Button,
  Group,
  Modal,
  NumberInput,
  Stack,
  Switch,
  Table,
  Textarea,
  TextInput,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { useState } from 'react'

import type { AppointmentType } from '../../types/appointment'
import { getErrorMessage } from '../../utils/errors'
import { useAppointmentTypes, useSaveAppointmentType } from './queries'

function TypeForm({ type, onDone }: { type: AppointmentType | null; onDone: () => void }) {
  const save = useSaveAppointmentType()
  const form = useForm({
    initialValues: {
      name: type?.name ?? '',
      duration_minutes: type?.duration_minutes ?? 30,
      instructions: type?.instructions ?? '',
      is_active: type?.is_active ?? true,
    },
    validate: {
      name: (value) => (value.trim() ? null : 'Required'),
      duration_minutes: (value) =>
        Number.isInteger(value) && value > 0 ? null : 'Whole number above 0',
    },
  })

  return (
    <form
      onSubmit={form.onSubmit((payload) =>
        save.mutate({ id: type?.id ?? null, payload }, { onSuccess: onDone }),
      )}
    >
      <Stack>
        {save.isError && (
          <Alert color="red" role="alert">
            {getErrorMessage(save.error)}
          </Alert>
        )}
        <TextInput label="Name" maxLength={100} required {...form.getInputProps('name')} />
        <NumberInput
          allowDecimal={false}
          label="Duration (minutes)"
          max={32767}
          min={1}
          required
          {...form.getInputProps('duration_minutes')}
        />
        <Textarea
          autosize
          label="Patient instructions"
          minRows={3}
          {...form.getInputProps('instructions')}
        />
        <Switch label="Active" {...form.getInputProps('is_active', { type: 'checkbox' })} />
        <Group justify="flex-end">
          <Button disabled={save.isPending} onClick={onDone} variant="default">
            Back
          </Button>
          <Button loading={save.isPending} type="submit">
            Save
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

export function AppointmentTypesModal({ onClose }: { onClose: () => void }) {
  const { data, error, isError } = useAppointmentTypes(true)
  // 'new' = create form. Type = edit form. null = list.
  const [target, setTarget] = useState<AppointmentType | 'new' | null>(null)

  return (
    <Modal onClose={onClose} opened size="lg" title="Appointment types">
      {target ? (
        <TypeForm onDone={() => setTarget(null)} type={target === 'new' ? null : target} />
      ) : (
        <Stack>
          {isError && <Alert color="red">{getErrorMessage(error)}</Alert>}
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Name</Table.Th>
                <Table.Th>Minutes</Table.Th>
                <Table.Th>Status</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data?.map((type) => (
                <Table.Tr key={type.id}>
                  <Table.Td>{type.name}</Table.Td>
                  <Table.Td>{type.duration_minutes}</Table.Td>
                  <Table.Td>{type.is_active ? 'Active' : 'Inactive'}</Table.Td>
                  <Table.Td ta="right">
                    <Button onClick={() => setTarget(type)} size="compact-sm" variant="default">
                      Edit
                    </Button>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Group justify="flex-end">
            <Button onClick={() => setTarget('new')}>Add type</Button>
          </Group>
        </Stack>
      )}
    </Modal>
  )
}
