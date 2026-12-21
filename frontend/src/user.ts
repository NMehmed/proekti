import type { User } from './api/types'

// What the others call this user: the name they filled in, or else the username.
export function fullName(user: User): string {
  return [user.first_name, user.last_name].filter(Boolean).join(' ') || user.username
}

// How somebody else is named in a project: with the username too, so that a
// filled-in name alone cannot pass for another person's.
export function nameWithUsername(user: User): string {
  const name = fullName(user)
  return name === user.username ? name : `${name} (@${user.username})`
}
