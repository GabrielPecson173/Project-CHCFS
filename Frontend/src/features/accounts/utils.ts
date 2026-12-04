import type { Account } from '../../types/account'

export function getAccountName(account: Account): string {
  return `${account.first_name} ${account.last_name}`.trim() || account.username
}
