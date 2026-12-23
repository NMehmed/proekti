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
import type { ProjectDocument } from '../api/types'
import { fill, messages } from '../messages'

interface DocumentDeleteDialogProps {
  document: ProjectDocument
  onClose: () => void
  // Called once the document is gone.
  onDeleted: () => void
}

// Deleting cannot be undone and takes the file with it, so the person is asked
// first; the history keeps the name.
export function DocumentDeleteDialog({
  document,
  onClose,
  onDeleted,
}: DocumentDeleteDialogProps) {
  const [message, setMessage] = useState('')
  const [deleting, setDeleting] = useState(false)

  async function handleDelete() {
    setDeleting(true)
    setMessage('')
    try {
      await api.deleteDocument(document.project_id, document.id)
      onDeleted()
    } catch (reason) {
      setMessage(errorMessage(reason))
      setDeleting(false)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="xs">
      <DialogTitle>{messages.documents.deleteTitle}</DialogTitle>
      <DialogContent>
        <Stack spacing={2}>
          {message && <Alert severity="error">{message}</Alert>}
          <Typography>
            {fill(messages.documents.deleteQuestion, { name: document.name })}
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
