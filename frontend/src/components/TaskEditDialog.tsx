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
import Delete from '@mui/icons-material/Delete'
import * as api from '../api/endpoints'
import { describeFailure } from '../api/client'
import type { Membership, Task, TaskStatus } from '../api/types'
import { messages } from '../messages'
import { taskReviewLine } from '../taskReview'
import { nameWithUsername } from '../user'
import { TaskComments } from './TaskComments'
import { TaskDeleteDialog } from './TaskDeleteDialog'
import { TaskReportView } from './TaskReportView'
import { TaskReviewChip } from './TaskReviewChip'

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
  // True while the lead is asked what has to be corrected.
  const [returning, setReturning] = useState(false)
  const [returnNote, setReturnNote] = useState('')
  const [deciding, setDeciding] = useState(false)
  const reviewLine = taskReviewLine(task)

  const assignee = assigneeId === '' ? null : Number(assigneeId)
  const due = dueDate || null
  const unchanged =
    title === task.title &&
    description === task.description &&
    assignee === (task.assignee?.id ?? null) &&
    status === task.status &&
    due === task.due_date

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
      showFailure(reason)
    }
  }

  // The lead's answer to a task that waits; the window closes once it is given.
  async function decide(decision: 'approved' | 'returned') {
    setDeciding(true)
    setMessage('')
    setFieldErrors({})
    try {
      await api.decideTaskReview(
        task.project_id,
        task.id,
        decision === 'returned' ? { decision, comment: returnNote } : { decision },
      )
      onSaved()
      onClose()
    } catch (reason) {
      showFailure(reason)
    } finally {
      setDeciding(false)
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
              <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                <TaskReviewChip task={task} />
                {reviewLine && (
                  <Typography color="text.secondary">{reviewLine}</Typography>
                )}
              </Stack>
              {/* A task that waits gets the lead's answer right here. */}
              {task.review_requested_at && (
                <Stack spacing={1.5}>
                  {!returning ? (
                    <Stack direction="row" spacing={1.5}>
                      <Button
                        variant="contained"
                        color="success"
                        disabled={deciding || !unchanged}
                        onClick={() => decide('approved')}
                      >
                        {messages.tasks.approve}
                      </Button>
                      <Button
                        variant="outlined"
                        color="warning"
                        disabled={deciding || !unchanged}
                        onClick={() => setReturning(true)}
                      >
                        {messages.tasks.returnForCorrection}
                      </Button>
                    </Stack>
                  ) : (
                    <Stack spacing={1.5}>
                      <TextField
                        label={messages.tasks.returnLabel}
                        value={returnNote}
                        onChange={(event) => setReturnNote(event.target.value)}
                        multiline
                        minRows={2}
                        fullWidth
                        autoFocus
                        error={Boolean(fieldErrors.comment)}
                        helperText={fieldErrors.comment}
                      />
                      <Stack direction="row" spacing={1.5}>
                        <Button
                          variant="contained"
                          color="warning"
                          disabled={deciding || !unchanged || !returnNote.trim()}
                          onClick={() => decide('returned')}
                        >
                          {messages.tasks.returnNow}
                        </Button>
                        <Button
                          color="inherit"
                          disabled={deciding}
                          onClick={() => {
                            setReturning(false)
                            setReturnNote('')
                          }}
                        >
                          {messages.common.cancel}
                        </Button>
                      </Stack>
                    </Stack>
                  )}
                  {/* Deciding closes the window, so it waits until the form is
                      saved and nothing of it would be lost. */}
                  {!unchanged && (
                    <Typography color="text.secondary">
                      {messages.tasks.decisionNeedsSaving}
                    </Typography>
                  )}
                </Stack>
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
              {/* The report is the assignee's word; the lead only reads it. */}
              <Divider />
              <TaskReportView task={task} />
              <Divider />
              <TaskComments
                projectId={task.project_id}
                taskId={task.id}
                canComment
                onAdded={onSaved}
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
