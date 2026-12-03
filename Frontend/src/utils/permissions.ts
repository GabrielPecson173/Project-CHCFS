import type { Role } from '../types/auth'

const WRITE_ROLES: readonly Role[] = ['health_center_admin', 'nurse_midwife']

/** UI hint only. Backend is the real enforcement. */
export function canWritePatients(role: Role | undefined): boolean {
  return role !== undefined && WRITE_ROLES.includes(role)
}

export function canWriteAppointments(role: Role | undefined): boolean {
  return role !== undefined && WRITE_ROLES.includes(role)
}
