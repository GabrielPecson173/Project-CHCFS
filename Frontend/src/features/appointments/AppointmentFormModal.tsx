import { Alert, Button, Group, Modal, Select, Stack, Textarea, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useDebouncedValue } from '@mantine/hooks'
import { notifications } from '@mantine/notifications'
import dayjs from 'dayjs'
import { useState, type ReactNode } from 'react'

import type { Appointment, AppointmentUpdate } from '../../types/appointment'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'
import { usePatients } from '../patients/queries'
import { useAppointmentTypes, useCreateAppointment, useUpdateAppointment } from './queries'
import { toInputValue, toIso } from './datetime'

interface FormValues {
  patient: string | null
  appointment_type: string | null
  scheduled_at: string
  notes: string
}

interface Props {
  appointment: Appointment | null
  /** YYYY-MM-DD. Prefills a new appointment at 8:00. */
  defaultDate?: string
  onClose: () => void
}

function PatientSelect(props: {
  value: string | null
  error?: ReactNode
  onChange: (value: string | null) => void
}) {
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<{ value: string; label: string } | null>(null)
  const [debounced] = useDebouncedValue(search, 300)
  // Selected label is not a search term.
  const term = debounced === selected?.label ? '' : debounced
  const { data, isFetching } = usePatients({ search: term })

  const options = (data?.results ?? []).map((patient) => ({
    value: String(patient.id),
    label: `${patient.patient_number} ${patient.full_name}`,
  }))
  if (selected && !options.some((option) => option.value === selected.value)) {
    options.unshift(selected)
  }

  return (
    <Select
      data={options}
      data-autofocus
      error={props.error}
      // Server does the filtering.
      filter={({ options }) => options}
      label="Patient"
      nothingFoundMessage={isFetching ? 'Searching…' : 'No patients found'}
      onChange={(value, option) => {
        setSelected(value ? option : null)
        props.onChange(value)
      }}
      onSearchChange={setSearch}
      placeholder="Search by name or number"
      required
      searchable
      searchValue={search}
      value={props.value}
    />
  )
}

function AppointmentForm({ appointment, defaultDate, onClose }: Props) {
  const create = useCreateAppointment()
  const update = useUpdateAppointment()
  const types = useAppointmentTypes()
  const [formError, setFormError] = useState<string | null>(null)
  const isSaving = create.isPending || update.isPending
  const initialTime = appointment ? toInputValue(appointment.scheduled_at) : ''

  const form = useForm<FormValues>({
    initialValues: {
      patient: appointment ? String(appointment.patient.id) : null,
      appointment_type: appointment ? String(appointment.appointment_type.id) : null,
      scheduled_at: initialTime || (defaultDate ? `${defaultDate}T08:00` : ''),
      notes: appointment?.notes ?? '',
    },
    validate: {
      patient: (value) => (value ? null : 'Required'),
      appointment_type: (value) => (value ? null : 'Required'),
      scheduled_at: (value) => {
        if (!value) return 'Required'
        return !appointment && !dayjs(value).isAfter(dayjs()) ? 'Must be in the future' : null
      },
    },
  })

  const typeList = types.data ?? []
  const current = appointment?.appointment_type
  const typeOptions = typeList.map((type) => ({ value: String(type.id), label: type.name }))
  // Current type may be inactive and missing from the list.
  if (current && !typeList.some((type) => type.id === current.id)) {
    typeOptions.push({ value: String(current.id), label: `${current.name} (inactive)` })
  }
  const selectedId = Number(form.values.appointment_type)
  const instructions =
    typeList.find((type) => type.id === selectedId)?.instructions ??
    (current?.id === selectedId ? current.instructions : '')

  async function handleSubmit(values: FormValues) {
    setFormError(null)
    const base = {
      appointment_type: Number(values.appointment_type),
      notes: values.notes.trim(),
    }
    try {
      if (appointment) {
        const payload: AppointmentUpdate = base
        // Input drops seconds. Send time only if the user changed it.
        if (values.scheduled_at !== initialTime) {
          payload.scheduled_at = toIso(values.scheduled_at)
        }
        await update.mutateAsync({ id: appointment.id, payload })
      } else {
        await create.mutateAsync({
          ...base,
          patient: Number(values.patient),
          scheduled_at: toIso(values.scheduled_at),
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
      message: appointment ? 'Appointment updated.' : 'Appointment booked.',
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
        {types.isError && <Alert color="red">{getErrorMessage(types.error)}</Alert>}

        {appointment ? (
          <TextInput disabled label="Patient" value={appointment.patient.full_name} />
        ) : (
          <PatientSelect
            error={form.errors.patient}
            onChange={(value) => form.setFieldValue('patient', value)}
            value={form.values.patient}
          />
        )}
        <Select
          allowDeselect={false}
          data={typeOptions}
          label="Appointment type"
          nothingFoundMessage="No types. Add one first."
          required
          searchable
          {...form.getInputProps('appointment_type')}
        />
        {instructions && (
          <Alert title="Instructions" style={{ whiteSpace: 'pre-line' }}>
            {instructions}
          </Alert>
        )}
        <TextInput
          label="Date and time"
          required
          type="datetime-local"
          {...form.getInputProps('scheduled_at')}
        />
        <Textarea autosize label="Notes" minRows={2} {...form.getInputProps('notes')} />

        <Group justify="flex-end">
          <Button disabled={isSaving} onClick={onClose} variant="default">
            Cancel
          </Button>
          <Button loading={isSaving} type="submit">
            {appointment ? 'Save changes' : 'Book appointment'}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** Render only while open. Pass appointment=null to create. */
export function AppointmentFormModal(props: Props) {
  return (
    <Modal
      onClose={props.onClose}
      opened
      title={props.appointment ? 'Edit appointment' : 'New appointment'}
    >
      <AppointmentForm {...props} />
    </Modal>
  )
}
