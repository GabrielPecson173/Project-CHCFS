import type { Role } from '../types/auth'

const PATIENT_WRITE_ROLES: readonly Role[] = ['health_center_admin', 'nurse_midwife']

/** UI hint only. Backend is the real enforcement. */
export function canWritePatients(role: Role | undefined): boolean {
  return role !== undefined && PATIENT_WRITE_ROLES.includes(role)
}