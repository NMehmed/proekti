import { useEffect, useMemo, useState, type ReactNode } from 'react'
import * as api from '../api/endpoints'
import { SESSION_EXPIRED_EVENT } from '../api/client'
import type { User } from '../api/types'
import { AuthContext, type AuthValue } from './authContext'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false

    async function start() {
      // Makes sure the browser has a CSRF cookie before the first form goes out.
      await api.getCsrfToken().catch(() => undefined)
      try {
        const me = await api.me()
        if (!cancelled) setUser(me)
      } catch {
        // A failed check leaves the visitor signed out; forms report their own errors.
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    void start()
    return () => {
      cancelled = true
    }
  }, [])

  // Any request that finds the session ended signs the user out everywhere.
  useEffect(() => {
    function onSessionExpired() {
      setUser(null)
    }
    window.addEventListener(SESSION_EXPIRED_EVENT, onSessionExpired)
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onSessionExpired)
  }, [])

  const value = useMemo<AuthValue>(
    () => ({
      user,
      loading,
      async login(username, password) {
        setUser(await api.login({ username, password }))
      },
      async register(username, email, password) {
        setUser(await api.register({ username, email, password }))
      },
      async logout() {
        try {
          await api.logout()
        } catch {
          // The session may already be over on the server; that is fine here.
        } finally {
          setUser(null)
        }
      },
      updateUser(next) {
        setUser(next)
      },
    }),
    [user, loading],
  )

  return <AuthContext value={value}>{children}</AuthContext>
}
