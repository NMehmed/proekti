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
import type { Checkpoint } from '../api/types'
import { fill, messages } from '../messages'

interface CheckpointDeleteDialogProps {
  checkpoint: Checkpoint
  onClose: () => void
  // Called once the checkpoint is gone.
  onDeleted: () => void
}

// Deleting cannot be undone, so the lead is asked first; the tasks stay.
export function CheckpointDeleteDialog({
  checkpoint,
  onClose,
  onDeleted,
}: CheckpointDeleteDialogProps) {
  const [message, setMessage] = useState('')
  const [deleting, setDeleting] = useState(false)

  async function handleDelete() {
    setDeleting(true)
    setMessage('')
    try {
      await api.deleteCheckpoint(checkpoint.project_id, checkpoint.id)
      onDeleted()
    } catch (reason) {
      setMessage(errorMessage(reason))
      setDeleting(false)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>{messages.checkpoints.deleteTitle}</DialogTitle>
      <DialogContent>
        <Stack spacing={2}>
          {message && <Alert severity="error">{message}</Alert>}
          <Typography>
            {fill(messages.checkpoints.deleteQuestion, { title: checkpoint.title })}
          </Typography>
        </Stack>
      </DialogContent>
      <DialogActions>
        {/* The safe answer has the focus: Enter does not delete. */}
        <Button onClick={onClose} color="inherit" autoFocus>
          {messages.common.cancel}
        </Button>
        <Button
          variant="contained"
          color="error"
          disabled={deleting}
          onClick={handleDelete}
        >
          {messages.common.delete}
        </Button>
      </DialogActions>
    </Dialog>
  )
}
