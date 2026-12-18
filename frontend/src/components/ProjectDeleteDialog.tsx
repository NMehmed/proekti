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
import type { ProjectWithRole } from '../api/types'
import { fill, messages } from '../messages'

interface ProjectDeleteDialogProps {
  project: ProjectWithRole
  onClose: () => void
  // Called once the project is gone.
  onDeleted: () => void
}

// Deleting cannot be undone, so the lead is asked first.
export function ProjectDeleteDialog({
  project,
  onClose,
  onDeleted,
}: ProjectDeleteDialogProps) {
  const [message, setMessage] = useState('')
  const [deleting, setDeleting] = useState(false)

  async function handleDelete() {
    setDeleting(true)
    setMessage('')
    try {
      await api.deleteProject(project.id)
      onDeleted()
    } catch (reason) {
      setMessage(errorMessage(reason))
      setDeleting(false)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>{messages.projects.deleteTitle}</DialogTitle>
      <DialogContent>
        <Stack spacing={2}>
          {message && <Alert severity="error">{message}</Alert>}
          <Typography>
            {fill(messages.projects.deleteQuestion, { name: project.name })}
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
