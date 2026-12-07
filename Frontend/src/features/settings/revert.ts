import type { SettingSource, SettingsScope } from '../../types/notification'

/** Source value meaning "saved in this scope". */
export function isSavedHere(source: SettingSource, scope: SettingsScope, isSystemAdmin: boolean) {
  const own: SettingSource = isSystemAdmin && scope === null ? 'global' : 'center'
  return source === own
}

export function revertLabel(scope: SettingsScope, isSystemAdmin: boolean) {
  return isSystemAdmin && scope === null ? 'Restore built-in' : 'Use global'
}
