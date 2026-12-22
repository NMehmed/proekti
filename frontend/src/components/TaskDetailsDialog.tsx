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
import type { Task, TaskStatus, TaskUpdateInput } from '../api/types'
import { formatDate } from '../format'
import { messages } from '../messages'
import { taskReviewLine } from '../taskReview'
import { nameWithUsername } from '../user'
import { StatusChip } from './StatusChip'
import { TaskComments } from './TaskComments'
import { TaskReportView } from './TaskReportView'
import { TaskReviewChip } from './TaskReviewChip'

const statuses: TaskStatus[] = ['todo', 'in_progress', 'done']

interface TaskDetailsDialogProps {
  task: Task
  // Whether this user may say how far the task is and write its report:
  // its assignee, unless they only watch.
  canSetStatus: boolean
  // Whether this user may write a comment about the task.
  canComment: boolean
  onClose: () => void
  onSaved: () => void
}

// What a task says about itself; who does it says here how far it is and,
// once it is done, how they did it.
export function TaskDetailsDialog({
  task,
  canSetStatus,
  canComment,
  onClose,
  onSaved,
}: TaskDetailsDialogProps) {
  const [status, setStatus] = useState<TaskStatus>(task.status)
  const [report, setReport] = useState(task.report)
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)
  const reviewLine = taskReviewLine(task)
  const unchanged = status === task.status && report === task.report
  // While the task stands before the lead, waiting or approved, its report stays
  // as it was; taking the task back into work ends that, here as on the server.
  const reportLocked =
    status === 'done' &&
    (task.review_requested_at !== null || task.review_decision === 'approved')

  function showFailure(reason: unknown) {
    const failure = describeFailure(reason)
    setMessage(failure.message)
    setFieldErrors(failure.fieldErrors)
    setSubmitting(false)
  }

  // A finished task carries its report; said here before the server says it.
  function checkReport(): boolean {
    const missing = status === 'done' && !report.trim()
    setFieldErrors((current) => ({
      ...current,
      report: missing ? messages.tasks.report.needed : '',
    }))
    return !missing
  }

  // What differs from the task as it is; nothing else is sent.
  function changes(): TaskUpdateInput {
    const payload: TaskUpdateInput = {}
    if (status !== task.status) payload.status = status
    if (report !== task.report) payload.report = report
    return payload
  }

  // Saves what was changed, does what comes afterwards, and closes the window.
  async function save(afterwards?: () => Promise<unknown>) {
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    try {
      const changed = changes()
      if (Object.keys(changed).length > 0) {
        await api.updateTask(task.project_id, task.id, changed)
      }
      if (afterwards) await afterwards()
      onSaved()
      onClose()
    } catch (reason) {
      showFailure(reason)
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (checkReport()) await save()
  }

  // A status or a report chosen but not saved yet goes to the lead together
  // with the sending.
  async function handleSendForReview() {
    if (checkReport()) {
      await save(() => api.sendTaskForReview(task.project_id, task.id))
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
            {canSetStatus ? (
              <TextField
                label={messages.tasks.report.label}
                value={report}
                onChange={(event) => setReport(event.target.value)}
                multiline
                minRows={3}
                maxRows={10}
                fullWidth
                slotProps={{ input: { readOnly: reportLocked } }}
                error={Boolean(fieldErrors.report)}
                helperText={
                  fieldErrors.report ||
                  (reportLocked ? messages.tasks.report.locked : messages.tasks.report.hint)
                }
              />
            ) : (
              <TaskReportView task={task} />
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
                disabled={submitting || unchanged}
              >
                {messages.common.save}
              </Button>
              {/* Only a finished task with its report goes to the lead, and only
                  once; one the lead has approved does not go again. */}
              {!task.review_requested_at &&
                task.review_decision !== 'approved' &&
                status === 'done' && (
                <Button
                  variant="outlined"
                  color="info"
                  disabled={submitting || !report.trim()}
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
