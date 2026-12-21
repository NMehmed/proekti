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
import type { Task } from '../api/types'
import { fill, messages } from '../messages'

interface TaskDeleteDialogProps {
  task: Task
  onClose: () => void
  // Called once the task is gone.
  onDeleted: () => void
}

// Deleting cannot be undone, so the lead is asked first.
export function TaskDeleteDialog({
  task,
  onClose,
  onDeleted,
}: TaskDeleteDialogProps) {
  const [message, setMessage] = useState('')
  const [deleting, setDeleting] = useState(false)

  async function handleDelete() {
    setDeleting(true)
    setMessage('')
    try {
      await api.deleteTask(task.project_id, task.id)
      onDeleted()
    } catch (reason) {
      setMessage(errorMessage(reason))
      setDeleting(false)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>{messages.tasks.deleteTitle}</DialogTitle>
      <DialogContent>
        <Stack spacing={2}>
          {message && <Alert severity="error">{message}</Alert>}
          <Typography>
            {fill(messages.tasks.deleteQuestion, { title: task.title })}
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
