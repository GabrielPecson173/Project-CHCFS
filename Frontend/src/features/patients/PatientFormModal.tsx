import { Alert, Button, Group, Modal, Stack, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import dayjs from 'dayjs'
import { useState } from 'react'

import type { Patient } from '../../types/patient'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'
import { useCreatePatient, useUpdatePatient } from './queries'

interface FormValues {
  full_name: string
  date_of_birth: string
  contact_number: string
  email: string
}

interface PatientFormProps {
  patient: Patient | null
  onClose: () => void
}

function PatientForm({ patient, onClose }: PatientFormProps) {
  const create = useCreatePatient()
  const update = useUpdatePatient(patient?.id ?? 0)
  const [formError, setFormError] = useState<string | null>(null)
  const isSaving = create.isPending || update.isPending

  const form = useForm<FormValues>({
    initialValues: {
      full_name: patient?.full_name ?? '',
      date_of_birth: patient?.date_of_birth ?? '',
      contact_number: patient?.contact_number ?? '',
      email: patient?.email ?? '',
    },
    validate: {
      full_name: (value) => (value.trim() ? null : 'Required'),
      date_of_birth: (value) => {
        if (!value) return 'Required'
        return value > dayjs().format('YYYY-MM-DD') ? 'Cannot be in the future' : null
      },
      contact_number: (value, values) =>
        value.trim() || values.email.trim() ? null : 'Contact number or email required',
    },
  })

  async function handleSubmit(values: FormValues) {
    setFormError(null)
    const payload = {
      full_name: values.full_name.trim(),
      date_of_birth: values.date_of_birth,
      contact_number: values.contact_number.trim(),
      email: values.email.trim(),
    }

    try {
      if (patient) {
        await update.mutateAsync(payload)
      } else {
        await create.mutateAsync(payload)
      }
    } catch (error) {
      const known = Object.fromEntries(
        Object.entries(getFieldErrors(error)).filter(([field]) => field in values),
      )
      if (Object.keys(known).length > 0) {
        form.setErrors(known)
      } else {
        setFormError(getErrorMessage(error))
      }
      return
    }

    notifications.show({
      color: 'green',
      message: patient ? 'Patient updated.' : 'Patient added.',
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
        <TextInput
          data-autofocus
          label="Full name"
          maxLength={150}
          required
          {...form.getInputProps('full_name')}
        />
        <TextInput
          label="Birth date"
          required
          type="date"
          {...form.getInputProps('date_of_birth')}
        />
        <TextInput
          autoComplete="off"
          label="Contact number"
          maxLength={30}
          {...form.getInputProps('contact_number')}
        />
        <TextInput
          autoComplete="off"
          label="Email"
          type="email"
          {...form.getInputProps('email')}
        />
        <Group justify="flex-end">
          <Button disabled={isSaving} onClick={onClose} variant="default">
            Cancel
          </Button>
          <Button loading={isSaving} type="submit">
            {patient ? 'Save changes' : 'Add patient'}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** Render only while open. Pass patient=null to create. */
export function PatientFormModal({ patient, onClose }: PatientFormProps) {
  return (
    <Modal
      onClose={onClose}
      opened
      title={patient ? 'Edit patient' : 'Add patient'}
    >
      <PatientForm onClose={onClose} patient={patient} />
    </Modal>
  )
}