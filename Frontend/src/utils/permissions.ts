import type { Role } from '../types/auth'

const WRITE_ROLES: readonly Role[] = ['health_center_admin', 'nurse_midwife']
const ATTEMPT_ROLES: readonly Role[] = [...WRITE_ROLES, 'bhw']
const STAFF_LIST_ROLES: readonly Role[] = [...WRITE_ROLES, 'system_admin']

function hasRole(role: Role | undefined, allowed: readonly Role[]): boolean {
  return role !== undefined && allowed.includes(role)
}

/** UI hint only. Backend is the real enforcement. */
export function canWritePatients(role: Role | undefined): boolean {
  return hasRole(role, WRITE_ROLES)
}

export function canWriteAppointments(role: Role | undefined): boolean {
  return hasRole(role, WRITE_ROLES)
}

/** Create, assign, close, escalate. */
export function canManageFollowUps(role: Role | undefined): boolean {
  return hasRole(role, WRITE_ROLES)
}

/** BHW may log attempts (assigned patients only; backend enforces). */
export function canLogContactAttempts(role: Role | undefined): boolean {
  return hasRole(role, ATTEMPT_ROLES)
}

export function canResolveEscalations(role: Role | undefined): boolean {
  return role === 'health_center_admin'
}

/** System Admin only. Create, edit, deactivate accounts, reset passwords. */
export function canManageAccounts(role: Role | undefined): boolean {
  return role === 'system_admin'
}

/** BHW gets 403 on the staff list. */
export function canListStaff(role: Role | undefined): boolean {
  return hasRole(role, STAFF_LIST_ROLES)
}

/** System Admin: global and any center. Health Center Admin: own center. */
export function canManageSettings(role: Role | undefined): boolean {
  return hasRole(role, ['system_admin', 'health_center_admin'])
}

/** Retry and cancel messages. */
export function canManageNotifications(role: Role | undefined): boolean {
  return hasRole(role, WRITE_ROLES)
}
