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
  Table,
  Text,
  Title,
} from '@mantine/core'
import { isAxiosError } from 'axios'
import dayjs from 'dayjs'
import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'

import { STATUS_COLORS, statusText } from '../features/appointments/status'
import { selectUser } from '../features/auth/authSlice'
import { AssignFollowUpModal } from '../features/followUps/AssignFollowUpModal'
import { CloseFollowUpModal } from '../features/followUps/CloseFollowUpModal'
import { EscalateFollowUpModal } from '../features/followUps/EscalateFollowUpModal'
import { FollowUpFlags } from '../features/followUps/FollowUpFlags'
import { LogAttemptModal } from '../features/followUps/LogAttemptModal'
import { ResolveEscalationModal } from '../features/followUps/ResolveEscalationModal'
import { useFollowUp } from '../features/followUps/queries'
import { useAppSelector } from '../hooks/redux'
import { ROLE_LABELS } from '../types/auth'
import {
  CHANNEL_LABELS,
  CLOSURE_REASON_LABELS,
  MAX_CONTACT_ATTEMPTS,
  OUTCOME_LABELS,
} from '../types/followUp'
import { getErrorMessage } from '../utils/errors'
import {
  canLogContactAttempts,
  canManageFollowUps,
  canResolveEscalations,
} from '../utils/permissions'

const formatDateTime = (value: string) => dayjs(value).format('DD MMM YYYY, h:mm A')

type Modal = 'assign' | 'attempt' | 'close' | 'escalate' | 'resolve' | null

function isNotFound(error: unknown): boolean {
  return isAxiosError(error) && error.response?.status === 404
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text component="div">{children || '—'}</Text>
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Paper withBorder p="md">
      <Stack gap="sm">
        <Title order={4}>{title}</Title>
        {children}
      </Stack>
    </Paper>
  )
}

export function FollowUpDetailPage() {
  const { followUpId } = useParams()
  const user = useAppSelector(selectUser)

  const [modal, setModal] = useState<Modal>(null)

  const id = Number(followUpId)
  const validId = Number.isInteger(id) && id > 0

  const { data: followUp, error, isPending, isError, refetch } = useFollowUp(id, validId)

  const showCenter = user?.role === 'system_admin'

  const back = (
    <Anchor component={Link} to="/follow-ups" size="sm">
      ← Back to follow-ups
    </Anchor>
  )

  if (!validId || (isError && isNotFound(error))) {
    return (
      <Stack align="flex-start">
        {back}
        <Alert color="red" title="Follow-up not found">
          This follow-up does not exist or you do not have access.
        </Alert>
      </Stack>
    )
  }

  if (isPending) return <Loader aria-label="Loading follow-up" />

  if (isError) {
    return (
      <Stack align="flex-start">
        {back}
        <Alert color="red" title="Could not load follow-up">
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

  const { appointment, patient } = followUp
  const canManage = canManageFollowUps(user?.role) && followUp.is_open
  const hasReached = followUp.contact_attempts.some((attempt) => attempt.is_successful)
  const attemptBlock = hasReached
    ? 'Patient already reached. Close the follow-up.'
    : followUp.attempt_count >= MAX_CONTACT_ATTEMPTS
      ? 'Maximum contact attempts reached.'
      : null
  const canLog = canLogContactAttempts(user?.role) && followUp.is_open
  const canEscalate = canManage && !followUp.has_active_escalation
  // Resolving is allowed after close too.
  const canResolve = canResolveEscalations(user?.role) && followUp.has_active_escalation
  const closeModal = () => setModal(null)

  return (
    <Stack>
      {back}

      <Group justify="space-between" align="flex-start">
        <div>
          <Group gap="sm">
            <Title order={2}>{patient.full_name}</Title>
            <FollowUpFlags followUp={followUp} />
          </Group>
          <Text c="dimmed">
            Patient no. {patient.patient_number} ·{' '}
            <Anchor component={Link} to={`/patients/${patient.id}`} size="sm">
              View patient
            </Anchor>
          </Text>
        </div>
        {(canManage || canLog || canResolve) && (
          <Stack align="flex-end" gap={4}>
            <Group gap="xs">
              {canLog && (
                <Button disabled={attemptBlock !== null} onClick={() => setModal('attempt')}>
                  Log attempt
                </Button>
              )}
              {canManage && (
                <>
                  <Button variant="default" onClick={() => setModal('assign')}>
                    Assign
                  </Button>
                  {canEscalate && (
                    <Button color="orange" variant="light" onClick={() => setModal('escalate')}>
                      Escalate
                    </Button>
                  )}
                  <Button color="red" variant="light" onClick={() => setModal('close')}>
                    Close
                  </Button>
                </>
              )}
              {canResolve && (
                <Button color="green" variant="light" onClick={() => setModal('resolve')}>
                  Resolve escalation
                </Button>
              )}
            </Group>
            {canLog && attemptBlock && (
              <Text c="dimmed" size="xs">
                {attemptBlock}
              </Text>
            )}
          </Stack>
        )}
      </Group>

      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <Section title="Appointment">
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <Field label="Date">{formatDateTime(appointment.scheduled_at)}</Field>
            <Field label="Type">{appointment.appointment_type.name}</Field>
            <Field label="Status">
              <Badge color={STATUS_COLORS[appointment.status]} variant="light">
                {statusText(appointment.status)}
              </Badge>
            </Field>
            {showCenter && <Field label="Health center">{followUp.health_center.name}</Field>}
          </SimpleGrid>
        </Section>

        <Section title="Follow-up">
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <Field label="Assigned to">
              {followUp.assigned_to
                ? `${followUp.assigned_to.full_name} (${ROLE_LABELS[followUp.assigned_to.role]})`
                : 'Unassigned'}
            </Field>
            <Field label="Contact attempts">
              {followUp.attempt_count}/{MAX_CONTACT_ATTEMPTS}
            </Field>
            <Field label="Created">{formatDateTime(followUp.created_at)}</Field>
            {followUp.closed_at && (
              <>
                <Field label="Closed">{formatDateTime(followUp.closed_at)}</Field>
                <Field label="Closure reason">
                  {followUp.closure_reason ? CLOSURE_REASON_LABELS[followUp.closure_reason] : ''}
                </Field>
                <Field label="Closed by">{followUp.closed_by?.full_name}</Field>
              </>
            )}
          </SimpleGrid>
        </Section>
      </SimpleGrid>

      <Section title="Contact attempts">
        {followUp.contact_attempts.length === 0 ? (
          <Text c="dimmed">No contact attempts yet.</Text>
        ) : (
          <Table.ScrollContainer minWidth={640}>
            <Table verticalSpacing="xs">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>#</Table.Th>
                  <Table.Th>When</Table.Th>
                  <Table.Th>Channel</Table.Th>
                  <Table.Th>Outcome</Table.Th>
                  <Table.Th>By</Table.Th>
                  <Table.Th>Notes</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {followUp.contact_attempts.map((attempt) => (
                  <Table.Tr key={attempt.id}>
                    <Table.Td>{attempt.attempt_number}</Table.Td>
                    <Table.Td>{formatDateTime(attempt.attempted_at)}</Table.Td>
                    <Table.Td>{CHANNEL_LABELS[attempt.channel]}</Table.Td>
                    <Table.Td>
                      <Badge color={attempt.is_successful ? 'green' : 'gray'} variant="light">
                        {OUTCOME_LABELS[attempt.outcome]}
                      </Badge>
                    </Table.Td>
                    <Table.Td>{attempt.staff?.full_name ?? '—'}</Table.Td>
                    <Table.Td>{attempt.notes || '—'}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Section>

      <Section title="Escalations">
        {followUp.escalations.length === 0 ? (
          <Text c="dimmed">No escalations.</Text>
        ) : (
          <Stack gap="sm">
            {followUp.escalations.map((escalation) => (
              <Paper withBorder key={escalation.id} p="sm">
                <Stack gap={4}>
                  <Group gap="xs">
                    <Badge color={escalation.resolved_at ? 'green' : 'orange'} variant="light">
                      {escalation.resolved_at ? 'Resolved' : 'Active'}
                    </Badge>
                    <Text size="sm" c="dimmed">
                      Flagged {formatDateTime(escalation.flagged_at)}
                      {escalation.flagged_by && ` by ${escalation.flagged_by.full_name}`}
                    </Text>
                  </Group>
                  <Text>{escalation.reason}</Text>
                  {escalation.resolved_at && (
                    <Text size="sm" c="dimmed">
                      Resolved {formatDateTime(escalation.resolved_at)}
                      {escalation.resolved_by && ` by ${escalation.resolved_by.full_name}`}
                      {escalation.resolution_notes && `: ${escalation.resolution_notes}`}
                    </Text>
                  )}
                </Stack>
              </Paper>
            ))}
          </Stack>
        )}
      </Section>

      {modal === 'assign' && <AssignFollowUpModal followUp={followUp} onClose={closeModal} />}
      {modal === 'attempt' && <LogAttemptModal followUp={followUp} onClose={closeModal} />}
      {modal === 'close' && <CloseFollowUpModal followUp={followUp} onClose={closeModal} />}
      {modal === 'escalate' && <EscalateFollowUpModal followUp={followUp} onClose={closeModal} />}
      {modal === 'resolve' && (
        <ResolveEscalationModal followUp={followUp} onClose={closeModal} />
      )}
    </Stack>
  )
}
