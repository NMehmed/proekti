import { useState, type FormEvent } from 'react'
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Link,
  Stack,
  TextField,
  Typography,
} from '@mui/material'
import {
  Link as RouterLink,
  Navigate,
  useLocation,
  useNavigate,
} from 'react-router-dom'
import { ApiError, errorMessage } from '../api/client'
import { useAuth } from '../auth/authContext'
import { AuthLayout } from '../components/AuthLayout'
import { PageLoader } from '../components/PageLoader'
import { messages } from '../messages'

export function LoginPage() {
  const { user, loading, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // After signing in, go back to the page that asked for it.
  const from = (location.state as { from?: string } | null)?.from
  const target = from && from !== '/login' ? from : '/'

  if (loading) return <PageLoader fullHeight />
  if (user) return <Navigate to={target} replace />

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setError('')
    try {
      await login(username, password)
      navigate(target, { replace: true })
    } catch (reason) {
      setError(
        reason instanceof ApiError && reason.status === 401
          ? messages.auth.invalidCredentials
          : errorMessage(reason),
      )
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title={messages.auth.login}
      footer={
        <Typography variant="body2">
          {messages.auth.noAccount}{' '}
          <Link component={RouterLink} to="/register">
            {messages.auth.register}
          </Link>
        </Typography>
      }
    >
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <Stack spacing={2.5}>
          {error && <Alert severity="error">{error}</Alert>}
          <TextField
            label={messages.auth.username}
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
            autoFocus
            fullWidth
          />
          <TextField
            label={messages.auth.password}
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            fullWidth
          />
          <Button
            type="submit"
            variant="contained"
            size="large"
            disabled={submitting}
            startIcon={
              submitting ? (
                <CircularProgress size={18} color="inherit" />
              ) : undefined
            }
          >
            {messages.auth.login}
          </Button>
        </Stack>
      </Box>
    </AuthLayout>
  )
}
