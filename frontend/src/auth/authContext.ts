import { createContext, useContext } from 'react'
import type { User } from '../api/types'

export interface AuthValue {
  // The signed-in user, or null for a visitor.
  user: User | null
  // True until it is known whether there is a session.
  loading: boolean
  login: (username: string, password: string) => Promise<void>
  register: (
    username: string,
    email: string,
    password: string,
  ) => Promise<void>
  logout: () => Promise<void>
  // Replaces the signed-in user, for example after the profile was saved.
  updateUser: (user: User) => void
}

export const AuthContext = createContext<AuthValue | null>(null)

export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth has to be used inside AuthProvider')
  return value
}
