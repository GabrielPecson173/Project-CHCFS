import { api } from './api'
import type { HealthCenter } from '../types/healthCenter'

/** System Admin only. Unpaginated. */
export async function listHealthCenters(signal?: AbortSignal): Promise<HealthCenter[]> {
  const { data } = await api.get<HealthCenter[]>('/health-centers/', { signal })
  return data
}
