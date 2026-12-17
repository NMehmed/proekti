import { useState, type FormEvent } from 'react'
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Stack,
  TextField,
} from '@mui/material'
import * as api from '../api/endpoints'
import { describeFailure } from '../api/client'
import type { ProjectWithRole } from '../api/types'
import { messages } from '../messages'

interface ProjectEditDialogProps {
  // The project as it is now; the form starts from these values.
  project: ProjectWithRole
  onClose: () => void
  onSaved: () => void
}

// It is shown only while open, so that the form always starts from the project.
export function ProjectEditDialog({
  project,
  onClose,
  onSaved,
}: ProjectEditDialogProps) {
  const [name, setName] = useState(project.name)
  const [description, setDescription] = useState(project.description)
  const [dueDate, setDueDate] = useState(project.due_date)
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    try {
      await api.updateProject(project.id, {
        name,
        description,
        due_date: dueDate,
      })
      onSaved()
      onClose()
    } catch (reason) {
      const failure = describeFailure(reason)
      setMessage(failure.message)
      setFieldErrors(failure.fieldErrors)
      setSubmitting(false)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{messages.projects.edit}</DialogTitle>
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <DialogContent>
          <Stack spacing={2.5}>
            {message && <Alert severity="error">{message}</Alert>}
            <TextField
              label={messages.projects.name}
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
              autoFocus
              fullWidth
              error={Boolean(fieldErrors.name)}
              helperText={fieldErrors.name}
            />
            <TextField
              label={messages.projects.description}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              multiline
              minRows={3}
              fullWidth
            />
            <TextField
              type="date"
              label={messages.projects.dueDate}
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
              required
              fullWidth
              error={Boolean(fieldErrors.due_date)}
              helperText={fieldErrors.due_date}
              slotProps={{ inputLabel: { shrink: true } }}
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} color="inherit">
            {messages.common.cancel}
          </Button>
          <Button type="submit" variant="contained" disabled={submitting}>
            {messages.common.save}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  )
}
