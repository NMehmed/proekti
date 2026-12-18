import { useState } from 'react'
import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Stack,
  Typography,
} from '@mui/material'
import * as api from '../api/endpoints'
import { errorMessage } from '../api/client'
import type { Membership } from '../api/types'
import { fill, messages } from '../messages'

interface MemberRemoveDialogProps {
  member: Membership
  onClose: () => void
  // Called once the person is out of the project.
  onRemoved: () => void
}

// Removing takes a person's access away, so the lead is asked first.
export function MemberRemoveDialog({
  member,
  onClose,
  onRemoved,
}: MemberRemoveDialogProps) {
  const [message, setMessage] = useState('')
  const [removing, setRemoving] = useState(false)

  async function handleRemove() {
    setRemoving(true)
    setMessage('')
    try {
      await api.removeMember(member.project_id, member.id)
      onRemoved()
      onClose()
    } catch (reason) {
      setMessage(errorMessage(reason))
      setRemoving(false)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>{messages.members.removeTitle}</DialogTitle>
      <DialogContent>
        <Stack spacing={2}>
          {message && <Alert severity="error">{message}</Alert>}
          <Typography>
            {fill(messages.members.removeQuestion, { name: member.user.username })}
          </Typography>
        </Stack>
      </DialogContent>
      <DialogActions>
        {/* The safe answer has the focus: Enter does not remove. */}
        <Button onClick={onClose} color="inherit" autoFocus>
          {messages.common.cancel}
        </Button>
        <Button
          variant="contained"
          color="error"
          disabled={removing}
          onClick={handleRemove}
        >
          {messages.members.remove}
        </Button>
      </DialogActions>
    </Dialog>
  )
}
