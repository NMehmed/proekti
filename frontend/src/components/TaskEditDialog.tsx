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
  Typography,
} from '@mui/material'
import Delete from '@mui/icons-material/Delete'
import * as api from '../api/endpoints'
import { describeFailure } from '../api/client'
import type { Membership, Task, TaskStatus } from '../api/types'
import { formatMoment } from '../format'
import { fill, messages } from '../messages'
import { nameWithUsername } from '../user'
import { TaskDeleteDialog } from './TaskDeleteDialog'

const statuses: TaskStatus[] = ['todo', 'in_progress', 'done']

interface TaskEditDialogProps {
  // The task as it is now; the form starts from these values.
  task: Task
  // Members of the project; only they can be assigned.
  members: Membership[]
  onClose: () => void
  onSaved: () => void
  // Called once the task is deleted.
  onDeleted: () => void
}

// The lead's view of a task: every field can be corrected, and the task can go.
// It is shown only while open, so that the form always starts from the task.
export function TaskEditDialog({
  task,
  members,
  onClose,
  onSaved,
  onDeleted,
}: TaskEditDialogProps) {
  const [title, setTitle] = useState(task.title)
  const [description, setDescription] = useState(task.description)
  const [assigneeId, setAssigneeId] = useState(
    task.assignee ? String(task.assignee.id) : '',
  )
  const [status, setStatus] = useState<TaskStatus>(task.status)
  const [dueDate, setDueDate] = useState(task.due_date ?? '')
  // True while the lead is asked to confirm the deleting.
  const [deleting, setDeleting] = useState(false)
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)

  const assignee = assigneeId === '' ? null : Number(assigneeId)
  const due = dueDate || null
  const unchanged =
    title === task.title &&
    description === task.description &&
    assignee === (task.assignee?.id ?? null) &&
    status === task.status &&
    due === task.due_date

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    try {
      await api.updateTask(task.project_id, task.id, {
        title,
        description,
        assignee_id: assignee,
        status,
        due_date: due,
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

  function handleDeleted() {
    // Both windows close: there is no task left to show.
    setDeleting(false)
    onDeleted()
    onClose()
  }

  return (
    <>
      <Dialog open onClose={onClose} fullWidth maxWidth="sm">
        <DialogTitle>{messages.tasks.edit}</DialogTitle>
        <Box component="form" onSubmit={handleSubmit} noValidate>
          <DialogContent>
            <Stack spacing={2.5}>
              {message && <Alert severity="error">{message}</Alert>}
              {task.review_requested_at && (
                <Typography color="info">
                  {fill(messages.tasks.sentForReviewOn, {
                    moment: formatMoment(task.review_requested_at),
                  })}
                </Typography>
              )}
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
            <Button
              color="error"
              startIcon={<Delete />}
              onClick={() => setDeleting(true)}
            >
              {messages.tasks.delete}
            </Button>
            {/* The deleting stands apart from the two answers of the form. */}
            <Box sx={{ flex: 1 }} />
            <Button onClick={onClose} color="inherit">
              {messages.common.cancel}
            </Button>
            <Button
              type="submit"
              variant="contained"
              disabled={submitting || unchanged}
            >
              {messages.common.save}
            </Button>
          </DialogActions>
        </Box>
      </Dialog>
      {deleting && (
        <TaskDeleteDialog
          task={task}
          onClose={() => setDeleting(false)}
          onDeleted={handleDeleted}
        />
      )}
    </>
  )
}
