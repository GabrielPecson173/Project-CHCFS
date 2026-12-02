import {
  Alert,
  Button,
  Group,
  Modal,
  Select,
  SimpleGrid,
  Stack,
  TextInput,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import dayjs from 'dayjs'
import { useState } from 'react'

import type { Patient, Sex } from '../../types/patient'
import { getErrorMessage, getFieldErrors } from '../../utils/errors'
import { useCreatePatient, useUpdatePatient } from './queries'

interface FormValues {
  first_name: string
  middle_name: string
  last_name: string
  suffix: string
  date_of_birth: string
  sex: Sex | ''
  contact_number: string
  email: string
  address_line: string
  purok_sitio: string
  barangay: string
  emergency_contact_name: string
  emergency_contact_phone: string
}

interface PatientFormProps {
  patient: Patient | null
  onClose: () => void
}

const SEX_OPTIONS = [
  { value: 'male', label: 'Male' },
  { value: 'female', label: 'Female' },
]

function trimValues(values: FormValues): FormValues {
  return {
    first_name: values.first_name.trim(),
    middle_name: values.middle_name.trim(),
    last_name: values.last_name.trim(),
    suffix: values.suffix.trim(),
    date_of_birth: values.date_of_birth,
    sex: values.sex,
    contact_number: values.contact_number.trim(),
    email: values.email.trim(),
    address_line: values.address_line.trim(),
    purok_sitio: values.purok_sitio.trim(),
    barangay: values.barangay.trim(),
    emergency_contact_name: values.emergency_contact_name.trim(),
    emergency_contact_phone: values.emergency_contact_phone.trim(),
  }
}

function PatientForm({ patient, onClose }: PatientFormProps) {
  const create = useCreatePatient()
  const update = useUpdatePatient(patient?.id ?? 0)
  const [formError, setFormError] = useState<string | null>(null)
  const isSaving = create.isPending || update.isPending

  const form = useForm<FormValues>({
    initialValues: {
      first_name: patient?.first_name ?? '',
      middle_name: patient?.middle_name ?? '',
      last_name: patient?.last_name ?? '',
      suffix: patient?.suffix ?? '',
      date_of_birth: patient?.date_of_birth ?? '',
      sex: patient?.sex ?? '',
      contact_number: patient?.contact_number ?? '',
      email: patient?.email ?? '',
      address_line: patient?.address_line ?? '',
      purok_sitio: patient?.purok_sitio ?? '',
      barangay: patient?.barangay ?? '',
      emergency_contact_name: patient?.emergency_contact_name ?? '',
      emergency_contact_phone: patient?.emergency_contact_phone ?? '',
    },
    validate: {
      first_name: (value) => (value.trim() ? null : 'Required'),
      last_name: (value) => (value.trim() ? null : 'Required'),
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
    const payload = trimValues(values)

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

        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput
            data-autofocus
            label="First name"
            maxLength={100}
            required
            {...form.getInputProps('first_name')}
          />
          <TextInput
            label="Middle name"
            maxLength={100}
            {...form.getInputProps('middle_name')}
          />
          <TextInput
            label="Last name"
            maxLength={100}
            required
            {...form.getInputProps('last_name')}
          />
          <TextInput
            label="Suffix"
            maxLength={20}
            placeholder="Jr., Sr., III"
            {...form.getInputProps('suffix')}
          />
          <TextInput
            label="Birth date"
            required
            type="date"
            {...form.getInputProps('date_of_birth')}
          />
          <Select
            clearable
            data={SEX_OPTIONS}
            label="Sex"
            {...form.getInputProps('sex')}
            value={form.values.sex || null}
            onChange={(value) => form.setFieldValue('sex', (value as Sex | null) ?? '')}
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
        </SimpleGrid>

        <TextInput
          label="Address"
          maxLength={200}
          placeholder="House number and street"
          {...form.getInputProps('address_line')}
        />
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput
            label="Purok / Sitio"
            maxLength={100}
            {...form.getInputProps('purok_sitio')}
          />
          <TextInput
            label="Barangay"
            maxLength={100}
            {...form.getInputProps('barangay')}
          />
          <TextInput
            label="Emergency contact name"
            maxLength={150}
            {...form.getInputProps('emergency_contact_name')}
          />
          <TextInput
            autoComplete="off"
            label="Emergency contact number"
            maxLength={30}
            {...form.getInputProps('emergency_contact_phone')}
          />
        </SimpleGrid>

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
      size="lg"
      title={patient ? 'Edit patient' : 'Add patient'}
    >
      <PatientForm onClose={onClose} patient={patient} />
    </Modal>
  )
}
