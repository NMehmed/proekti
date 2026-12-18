import { useState, type FormEvent } from 'react'
import {
  Alert,
  Box,
  Button,
  Card,
  CardActions,
  CardContent,
  Stack,
  TextField,
  Typography,
} from '@mui/material'
import * as api from '../api/endpoints'
import { describeFailure } from '../api/client'
import type { User } from '../api/types'
import { useAuth } from '../auth/authContext'
import { messages } from '../messages'

export function ProfilePage() {
  const { user, updateUser } = useAuth()
  if (!user) return null
  return <ProfileForm user={user} onSaved={updateUser} />
}

// Filled in by the participant so that the others in a project see who they are.
function ProfileForm({
  user,
  onSaved,
}: {
  user: User
  onSaved: (user: User) => void
}) {
  const [firstName, setFirstName] = useState(user.first_name)
  const [lastName, setLastName] = useState(user.last_name)
  const [email, setEmail] = useState(user.email)
  const [position, setPosition] = useState(user.position)
  const [saved, setSaved] = useState(false)
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)
  const nothingChanged =
    firstName === user.first_name &&
    lastName === user.last_name &&
    email === user.email &&
    position === user.position

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setSaved(false)
    setMessage('')
    setFieldErrors({})
    try {
      onSaved(
        await api.updateMe({
          first_name: firstName,
          last_name: lastName,
          email,
          position,
        }),
      )
      setSaved(true)
    } catch (reason) {
      const failure = describeFailure(reason)
      setMessage(failure.message)
      setFieldErrors(failure.fieldErrors)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Stack spacing={3}>
      <Box>
        <Typography variant="h4" component="h1">
          {messages.profile.title}
        </Typography>
        <Typography color="text.secondary">{messages.profile.intro}</Typography>
      </Box>
      <Card sx={{ maxWidth: 560 }}>
        <Box component="form" onSubmit={handleSubmit} noValidate>
          <CardContent>
            <Stack spacing={2.5}>
              {saved && <Alert severity="success">{messages.profile.saved}</Alert>}
              {message && <Alert severity="error">{message}</Alert>}
              <TextField
                label={messages.auth.username}
                value={user.username}
                disabled
                fullWidth
              />
              <TextField
                label={messages.profile.firstName}
                value={firstName}
                onChange={(event) => setFirstName(event.target.value)}
                autoFocus
                fullWidth
                error={Boolean(fieldErrors.first_name)}
                helperText={fieldErrors.first_name}
              />
              <TextField
                label={messages.profile.lastName}
                value={lastName}
                onChange={(event) => setLastName(event.target.value)}
                fullWidth
                error={Boolean(fieldErrors.last_name)}
                helperText={fieldErrors.last_name}
              />
              <TextField
                type="email"
                label={messages.profile.email}
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                fullWidth
                error={Boolean(fieldErrors.email)}
                helperText={fieldErrors.email}
              />
              <TextField
                label={messages.profile.position}
                value={position}
                onChange={(event) => setPosition(event.target.value)}
                fullWidth
                error={Boolean(fieldErrors.position)}
                helperText={fieldErrors.position || messages.profile.positionHint}
              />
            </Stack>
          </CardContent>
          <CardActions>
            <Button
              type="submit"
              variant="contained"
              disabled={submitting || nothingChanged}
            >
              {messages.common.save}
            </Button>
          </CardActions>
        </Box>
      </Card>
    </Stack>
  )
}
