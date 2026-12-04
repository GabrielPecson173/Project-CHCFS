import { api } from './api'
import type {
  ClosureReason,
  ContactAttemptCreate,
  FollowUp,
  FollowUpCreate,
  FollowUpListParams,
} from '../types/followUp'
import type { Paginated } from '../types/pagination'

export async function listFollowUps(
  { page = 1, isOpen, overdue, escalated, assignedTo, patient }: FollowUpListParams = {},
  signal?: AbortSignal,
): Promise<Paginated<FollowUp>> {
  const { data } = await api.get<Paginated<FollowUp>>('/follow-ups/', {
    // Backend expects "true" / "false". axios drops undefined params.
    params: {
      page,
      is_open: isOpen === undefined ? undefined : String(isOpen),
      overdue: overdue === undefined ? undefined : String(overdue),
      escalated: escalated === undefined ? undefined : String(escalated),
      assigned_to: assignedTo,
      patient,
    },
    signal,
  })
  return data
}

export async function getFollowUp(id: number, signal?: AbortSignal): Promise<FollowUp> {
  const { data } = await api.get<FollowUp>(`/follow-ups/${id}/`, { signal })
  return data
}

export async function createFollowUp(payload: FollowUpCreate): Promise<FollowUp> {
  const { data } = await api.post<FollowUp>('/follow-ups/', payload)
  return data
}

/** `null` clears the assignee. */
export async function assignFollowUp(
  id: number,
  assignedTo: number | null,
): Promise<FollowUp> {
  const { data } = await api.post<FollowUp>(`/follow-ups/${id}/assign/`, {
    assigned_to: assignedTo,
  })
  return data
}

export async function logContactAttempt(
  id: number,
  payload: ContactAttemptCreate,
): Promise<FollowUp> {
  const { data } = await api.post<FollowUp>(`/follow-ups/${id}/attempts/`, payload)
  return data
}

export async function closeFollowUp(id: number, reason: ClosureReason): Promise<FollowUp> {
  const { data } = await api.post<FollowUp>(`/follow-ups/${id}/close/`, { reason })
  return data
}

export async function escalateFollowUp(id: number, reason: string): Promise<FollowUp> {
  const { data } = await api.post<FollowUp>(`/follow-ups/${id}/escalate/`, { reason })
  return data
}

export async function resolveEscalation(
  id: number,
  resolutionNotes?: string,
): Promise<FollowUp> {
  const { data } = await api.post<FollowUp>(`/follow-ups/${id}/escalation/resolve/`, {
    resolution_notes: resolutionNotes,
  })
  return data
}
