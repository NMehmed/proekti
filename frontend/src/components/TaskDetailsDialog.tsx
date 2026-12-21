import { useState, type FormEvent } from 'react'
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from '@mui/material'
import * as api from '../api/endpoints'
import { describeFailure } from '../api/client'
import type { Task, TaskStatus } from '../api/types'
import { formatDate } from '../format'
import { messages } from '../messages'
import { taskReviewLine } from '../taskReview'
import { nameWithUsername } from '../user'
import { StatusChip } from './StatusChip'
import { TaskComments } from './TaskComments'
import { TaskReviewChip } from './TaskReviewChip'

const statuses: TaskStatus[] = ['todo', 'in_progress', 'done']

interface TaskDetailsDialogProps {
  task: Task
  // Whether this user may say how far the task is: its assignee or the lead.
  canSetStatus: boolean
  // Whether this user may write a comment about the task.
  canComment: boolean
  onClose: () => void
  onSaved: () => void
}

// What a task says about itself; who does it says here how far it is.
export function TaskDetailsDialog({
  task,
  canSetStatus,
  canComment,
  onClose,
  onSaved,
}: TaskDetailsDialogProps) {
  const [status, setStatus] = useState<TaskStatus>(task.status)
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)
  const reviewLine = taskReviewLine(task)

  function showFailure(reason: unknown) {
    const failure = describeFailure(reason)
    setMessage(failure.message)
    setFieldErrors(failure.fieldErrors)
    setSubmitting(false)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    try {
      await api.updateTask(task.project_id, task.id, { status })
      onSaved()
      onClose()
    } catch (reason) {
      showFailure(reason)
    }
  }

  // A status chosen but not saved yet goes to the lead together with the sending.
  async function handleSendForReview() {
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    try {
      if (status !== task.status) {
        await api.updateTask(task.project_id, task.id, { status })
      }
      await api.sendTaskForReview(task.project_id, task.id)
      onSaved()
      onClose()
    } catch (reason) {
      showFailure(reason)
    }
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{messages.tasks.details}</DialogTitle>
      {/* Only somebody who may set the status gets a button that submits. */}
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <DialogContent>
          <Stack spacing={2}>
            {message && <Alert severity="error">{message}</Alert>}
            <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
              <Typography variant="h6" component="p">
                {task.title}
              </Typography>
              {!canSetStatus && <StatusChip status={task.status} />}
              <TaskReviewChip task={task} />
            </Stack>
            {/* The description keeps the line breaks it was written with. */}
            {task.description ? (
              <Typography sx={{ whiteSpace: 'pre-wrap' }}>
                {task.description}
              </Typography>
            ) : (
              <Typography color="text.secondary">
                {messages.tasks.noDescription}
              </Typography>
            )}
            <Divider />
            {canSetStatus && (
              <TextField
                select
                label={messages.tasks.status}
                value={status}
                onChange={(event) =>
                  setStatus(event.target.value as TaskStatus)
                }
                fullWidth
                error={Boolean(fieldErrors.status)}
                helperText={fieldErrors.status}
              >
                {statuses.map((option) => (
                  <MenuItem key={option} value={option}>
                    {messages.statuses[option]}
                  </MenuItem>
                ))}
              </TextField>
            )}
            {reviewLine && <Typography color="text.secondary">{reviewLine}</Typography>}
            <Typography color="text.secondary">
              {`${messages.tasks.assignee}: ${
                task.assignee
                  ? nameWithUsername(task.assignee)
                  : messages.tasks.noAssignee
              }`}
            </Typography>
            {task.due_date && (
              <Typography color="text.secondary">
                {`${messages.tasks.dueDate}: ${formatDate(task.due_date)}`}
              </Typography>
            )}
            <Divider />
            <TaskComments
              projectId={task.project_id}
              taskId={task.id}
              canComment={canComment}
              onAdded={onSaved}
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          {canSetStatus ? (
            <>
              <Button onClick={onClose} color="inherit">
                {messages.common.cancel}
              </Button>
              <Button
                type="submit"
                variant="contained"
                disabled={submitting || status === task.status}
              >
                {messages.common.save}
              </Button>
              {/* Only a finished task goes to the lead, and only once. */}
              {!task.review_requested_at && status === 'done' && (
                <Button
                  variant="outlined"
                  color="info"
                  disabled={submitting}
                  onClick={handleSendForReview}
                >
                  {messages.tasks.sendForReview}
                </Button>
              )}
            </>
          ) : (
            <Button onClick={onClose} variant="contained" autoFocus>
              {messages.common.close}
            </Button>
          )}
        </DialogActions>
      </Box>
    </Dialog>
  )
}
