import { useState, type FormEvent } from 'react'
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  MenuItem,
  Stack,
  TextField,
} from '@mui/material'
import * as api from '../api/endpoints'
import { ApiError, errorMessage } from '../api/client'
import type { Membership, Role } from '../api/types'
import { useLoad } from '../api/useLoad'
import { messages } from '../messages'

// The roles a participant can be given; the lead's own role is not among them.
const roles: Role[] = ['admin', 'member', 'viewer']

interface MemberAddDialogProps {
  open: boolean
  projectId: number
  // The current members, so that they are not offered again.
  members: Membership[]
  onClose: () => void
  onAdded: () => void
}

export function MemberAddDialog({
  open,
  projectId,
  members,
  onClose,
  onAdded,
}: MemberAddDialogProps) {
  const [userId, setUserId] = useState('')
  // The chosen role; null means the usual one for a participant.
  const [chosenRole, setChosenRole] = useState<Role | null>(null)
  const role: Role = chosenRole ?? 'member'
  const [message, setMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const { data: users } = useLoad(api.listUsers, open ? 'users' : null)
  const memberIds = new Set(members.map((member) => member.user.id))
  const candidates = (users ?? []).filter((user) => !memberIds.has(user.id))

  function handleClose() {
    setUserId('')
    setChosenRole(null)
    setMessage('')
    setSubmitting(false)
    onClose()
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setMessage('')
    try {
      await api.addMember(projectId, { user_id: Number(userId), role })
      handleClose()
      onAdded()
    } catch (reason) {
      setMessage(
        reason instanceof ApiError && reason.status === 409
          ? messages.members.alreadyMember
          : errorMessage(reason),
      )
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onClose={handleClose} fullWidth maxWidth="xs">
      <DialogTitle>{messages.members.add}</DialogTitle>
      <DialogContent>
        {candidates.length === 0 ? (
          <Alert severity="info">{messages.members.noCandidates}</Alert>
        ) : (
          <Box id="add-member-form" component="form" onSubmit={handleSubmit} noValidate>
            <Stack spacing={2.5} sx={{ pt: 1 }}>
              {message && <Alert severity="error">{message}</Alert>}
              <TextField
                select
                label={messages.members.user}
                value={userId}
                onChange={(event) => setUserId(event.target.value)}
                required
                autoFocus
                fullWidth
              >
                {candidates.map((user) => (
                  <MenuItem key={user.id} value={String(user.id)}>
                    {user.username}
                  </MenuItem>
                ))}
              </TextField>
              <TextField
                select
                label={messages.members.role}
                value={role}
                onChange={(event) => setChosenRole(event.target.value as Role)}
                fullWidth
              >
                {roles.map((option) => (
                  <MenuItem key={option} value={option}>
                    {messages.roles[option]}
                  </MenuItem>
                ))}
              </TextField>
            </Stack>
          </Box>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={handleClose} color="inherit">
          {messages.common.cancel}
        </Button>
        <Button
          type="submit"
          form="add-member-form"
          variant="contained"
          disabled={submitting || candidates.length === 0}
        >
          {messages.common.add}
        </Button>
      </DialogActions>
    </Dialog>
  )
}
