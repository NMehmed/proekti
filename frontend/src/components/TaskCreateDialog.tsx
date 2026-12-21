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
import { describeFailure } from '../api/client'
import type { Membership, TaskStatus } from '../api/types'
import { messages } from '../messages'
import { nameWithUsername } from '../user'

const statuses: TaskStatus[] = ['todo', 'in_progress', 'done']

interface TaskCreateDialogProps {
  open: boolean
  projectId: number
  // Members of the project; only they can be assigned.
  members: Membership[]
  onClose: () => void
  onCreated: () => void
}

export function TaskCreateDialog({
  open,
  projectId,
  members,
  onClose,
  onCreated,
}: TaskCreateDialogProps) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [assigneeId, setAssigneeId] = useState('')
  const [status, setStatus] = useState<TaskStatus>('todo')
  const [dueDate, setDueDate] = useState('')
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)

  function reset() {
    setTitle('')
    setDescription('')
    setAssigneeId('')
    setStatus('todo')
    setDueDate('')
    setMessage('')
    setFieldErrors({})
    setSubmitting(false)
  }

  function handleClose() {
    reset()
    onClose()
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    try {
      await api.createTask(projectId, {
        title,
        description,
        assignee_id: assigneeId === '' ? null : Number(assigneeId),
        status,
        due_date: dueDate || null,
      })
      handleClose()
      onCreated()
    } catch (reason) {
      const failure = describeFailure(reason)
      setMessage(failure.message)
      setFieldErrors(failure.fieldErrors)
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onClose={handleClose} fullWidth maxWidth="sm">
      <DialogTitle>{messages.tasks.create}</DialogTitle>
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <DialogContent>
          <Stack spacing={2.5}>
            {message && <Alert severity="error">{message}</Alert>}
            <TextField
              label={messages.tasks.titleLabel}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              required
              autoFocus
              fullWidth
              error={Boolean(fieldErrors.title)}
              helperText={fieldErrors.title}
            />
            <TextField
              label={messages.tasks.description}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              multiline
              minRows={3}
              fullWidth
            />
            <TextField
              select
              label={messages.tasks.assignee}
              value={assigneeId}
              onChange={(event) => setAssigneeId(event.target.value)}
              fullWidth
              error={Boolean(fieldErrors.assignee_id)}
              helperText={fieldErrors.assignee_id}
            >
              <MenuItem value="">{messages.tasks.noAssignee}</MenuItem>
              {members.map((member) => (
                <MenuItem key={member.id} value={String(member.user.id)}>
                  {nameWithUsername(member.user)}
                </MenuItem>
              ))}
            </TextField>
            <TextField
              select
              label={messages.tasks.status}
              value={status}
              onChange={(event) => setStatus(event.target.value as TaskStatus)}
              fullWidth
            >
              {statuses.map((option) => (
                <MenuItem key={option} value={option}>
                  {messages.statuses[option]}
                </MenuItem>
              ))}
            </TextField>
            <TextField
              type="date"
              label={messages.tasks.dueDate}
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
              fullWidth
              slotProps={{ inputLabel: { shrink: true } }}
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={handleClose} color="inherit">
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
