import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/authContext'
import { PageLoader } from './PageLoader'

// Keeps the pages behind it for signed-in users and remembers where the
// visitor wanted to go, so the login page can send them there afterwards.
export function RequireAuth() {
  const { user, loading } = useAuth()
  const location = useLocation()

  if (loading) return <PageLoader fullHeight />
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <Outlet />
}
