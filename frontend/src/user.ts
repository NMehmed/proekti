import type { User } from './api/types'

// What the others call this user: the name they filled in, or else the username.
export function fullName(user: User): string {
  return [user.first_name, user.last_name].filter(Boolean).join(' ') || user.username
}
