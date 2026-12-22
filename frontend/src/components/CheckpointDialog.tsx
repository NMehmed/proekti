import { useState, type FormEvent, type ReactNode } from 'react'
import {
  Alert,
  Box,
  Button,
  Chip,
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
import type { Checkpoint, CheckpointStatus, Membership, Task } from '../api/types'
import { messages } from '../messages'
import { nameWithUsername } from '../user'

const statuses: CheckpointStatus[] = ['unfinished', 'finished', 'overdue']

// Whether two lists hold the same tasks, whatever their order.
function sameTasks(left: number[], right: number[]): boolean {
  return left.length === right.length && left.every((id) => right.includes(id))
}

interface CheckpointDialogProps {
  projectId: number
  // The checkpoint being changed; null while a new one is being made.
  checkpoint: Checkpoint | null
  // Members of the project; only they can be answerable for a checkpoint.
  members: Membership[]
  // The tasks of the project; only they can be linked to it.
  tasks: Task[]
  onClose: () => void
  onSaved: () => void
}

// The lead's form for a checkpoint: what the stage is to produce, who answers
// for it, by when, and which tasks belong to it.
// It is shown only while open, so that the form always starts from the checkpoint.
export function CheckpointDialog({
  projectId,
  checkpoint,
  members,
  tasks,
  onClose,
  onSaved,
}: CheckpointDialogProps) {
  const [title, setTitle] = useState(checkpoint?.title ?? '')
  const [expectedResult, setExpectedResult] = useState(checkpoint?.expected_result ?? '')
  const [responsibleId, setResponsibleId] = useState(
    checkpoint?.responsible ? String(checkpoint.responsible.id) : '',
  )
  const [dueDate, setDueDate] = useState(checkpoint?.due_date ?? '')
  const [status, setStatus] = useState<CheckpointStatus>(
    checkpoint?.status ?? 'unfinished',
  )
  const [taskIds, setTaskIds] = useState<number[]>(
    checkpoint?.tasks.map((task) => task.id) ?? [],
  )
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)

  const titleOf = (id: number) => tasks.find((task) => task.id === id)?.title ?? String(id)
  const unchanged =
    checkpoint !== null &&
    title === checkpoint.title &&
    expectedResult === checkpoint.expected_result &&
    responsibleId === (checkpoint.responsible ? String(checkpoint.responsible.id) : '') &&
    dueDate === (checkpoint.due_date ?? '') &&
    status === checkpoint.status &&
    sameTasks(taskIds, checkpoint.tasks.map((task) => task.id))

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    const payload = {
      title,
      expected_result: expectedResult,
      responsible_id: responsibleId === '' ? null : Number(responsibleId),
      due_date: dueDate || null,
      status,
      task_ids: taskIds,
    }
    try {
      if (checkpoint) {
        await api.updateCheckpoint(projectId, checkpoint.id, payload)
      } else {
        await api.createCheckpoint(projectId, payload)
      }
      onSaved()
      onClose()
    } catch (reason) {
      const failure = describeFailure(reason)
      setMessage(failure.message)
      setFieldErrors(failure.fieldErrors)
      setSubmitting(false)
    }
  }

  // The chosen tasks stand in the field as chips with their names.
  function renderTasks(selected: unknown): ReactNode {
    return (
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
        {(selected as number[]).map((id) => (
          <Chip key={id} size="small" label={titleOf(id)} />
        ))}
      </Box>
    )
  }

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>
        {checkpoint ? messages.checkpoints.edit : messages.checkpoints.create}
      </DialogTitle>
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <DialogContent>
          <Stack spacing={2.5}>
            {message && <Alert severity="error">{message}</Alert>}
            <TextField
              label={messages.checkpoints.nameLabel}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              required
              autoFocus
              fullWidth
              error={Boolean(fieldErrors.title)}
              helperText={fieldErrors.title}
            />
            <TextField
              label={messages.checkpoints.expectedResult}
              value={expectedResult}
              onChange={(event) => setExpectedResult(event.target.value)}
              multiline
              minRows={3}
              fullWidth
              error={Boolean(fieldErrors.expected_result)}
              helperText={fieldErrors.expected_result}
            />
            <TextField
              select
              label={messages.checkpoints.responsible}
              value={responsibleId}
              onChange={(event) => setResponsibleId(event.target.value)}
              fullWidth
              error={Boolean(fieldErrors.responsible_id)}
              helperText={fieldErrors.responsible_id}
            >
              <MenuItem value="">{messages.checkpoints.noResponsible}</MenuItem>
              {members.map((member) => (
                <MenuItem key={member.id} value={String(member.user.id)}>
                  {nameWithUsername(member.user)}
                </MenuItem>
              ))}
            </TextField>
            {/* A date that has passed cannot be chosen anew; one that is there may stay. */}
            <TextField
              type="date"
              label={messages.checkpoints.dueDate}
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
              fullWidth
              error={Boolean(fieldErrors.due_date)}
              helperText={fieldErrors.due_date}
              slotProps={{ inputLabel: { shrink: true } }}
            />
            {/* The status is the lead's own word; a passed deadline changes nothing. */}
            <TextField
              select
              label={messages.checkpoints.status}
              value={status}
              onChange={(event) => setStatus(event.target.value as CheckpointStatus)}
              fullWidth
              error={Boolean(fieldErrors.status)}
              helperText={fieldErrors.status}
            >
              {statuses.map((option) => (
                <MenuItem key={option} value={option}>
                  {messages.checkpoints.statuses[option]}
                </MenuItem>
              ))}
            </TextField>
            <TextField
              select
              label={messages.checkpoints.tasks}
              value={taskIds}
              // A select of several values hands over their ids.
              onChange={(event) =>
                setTaskIds(event.target.value as unknown as number[])
              }
              fullWidth
              disabled={tasks.length === 0}
              error={Boolean(fieldErrors.task_ids)}
              helperText={
                fieldErrors.task_ids ||
                (tasks.length === 0 ? messages.checkpoints.noTasksToLink : undefined)
              }
              slotProps={{
                select: { multiple: true, renderValue: renderTasks },
              }}
            >
              {tasks.map((task) => (
                <MenuItem key={task.id} value={task.id}>
                  {task.title}
                </MenuItem>
              ))}
            </TextField>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} color="inherit">
            {messages.common.cancel}
          </Button>
          {/* A new checkpoint needs a name; a changed one saves only what differs. */}
          <Button
            type="submit"
            variant="contained"
            disabled={submitting || !title.trim() || unchanged}
          >
            {messages.common.save}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  )
}
