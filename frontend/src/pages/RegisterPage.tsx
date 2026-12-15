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
import { Link as RouterLink, Navigate } from 'react-router-dom'
import { ApiError, describeFailure } from '../api/client'
import { useAuth } from '../auth/authContext'
import { AuthLayout } from '../components/AuthLayout'
import { PageLoader } from '../components/PageLoader'
import { messages } from '../messages'

export function RegisterPage() {
  const { user, loading, register } = useAuth()
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)

  if (loading) return <PageLoader fullHeight />
  if (user) return <Navigate to="/" replace />

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    try {
      await register(username, email, password)
    } catch (reason) {
      const failure = describeFailure(reason)
      setMessage(
        reason instanceof ApiError && reason.status === 409
          ? messages.auth.usernameTaken
          : failure.message,
      )
      setFieldErrors(failure.fieldErrors)
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title={messages.auth.register}
      footer={
        <Typography variant="body2">
          {messages.auth.haveAccount}{' '}
          <Link component={RouterLink} to="/login">
            {messages.auth.login}
          </Link>
        </Typography>
      }
    >
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <Stack spacing={2.5}>
          {message && <Alert severity="error">{message}</Alert>}
          <TextField
            label={messages.auth.username}
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
            autoFocus
            fullWidth
            error={Boolean(fieldErrors.username)}
            helperText={fieldErrors.username}
          />
          <TextField
            label={messages.auth.email}
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            fullWidth
            error={Boolean(fieldErrors.email)}
            helperText={fieldErrors.email}
          />
          <TextField
            label={messages.auth.password}
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            fullWidth
            error={Boolean(fieldErrors.password)}
            helperText={fieldErrors.password}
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
            {messages.auth.register}
          </Button>
        </Stack>
      </Box>
    </AuthLayout>
  )
}
