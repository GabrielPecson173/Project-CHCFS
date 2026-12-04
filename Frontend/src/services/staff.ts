import { api } from './api'
import type { Paginated } from '../types/pagination'
import type { StaffListParams, StaffMember } from '../types/staff'

/** Follows pagination. Staff lists are small. BHW gets 403. */
export async function listStaff(
  { roles, search }: StaffListParams = {},
  signal?: AbortSignal,
): Promise<StaffMember[]> {
  const staff: StaffMember[] = []
  let page = 1
  let hasNext = true
  while (hasNext) {
    const { data } = await api.get<Paginated<StaffMember>>('/auth/staff/', {
      params: {
        page,
        role: roles?.join(',') || undefined,
        search: search?.trim() || undefined,
      },
      signal,
    })
    staff.push(...data.results)
    hasNext = data.next !== null
    page += 1
  }
  return staff
}
