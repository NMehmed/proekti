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
  List,
  ListItem,
  ListItemText,
  Stack,
  TextField,
  Typography,
} from '@mui/material'
import * as api from '../api/endpoints'
import { describeFailure } from '../api/client'
import type { MemberDetails, Task } from '../api/types'
import { formatMoment } from '../format'
import { fill, messages } from '../messages'
import { nameWithUsername } from '../user'
import { MemberStatusChip } from './MemberStatusChip'
import { ProjectProgress } from './ProjectProgress'
import { RoleChip } from './RoleChip'
import { StatusChip } from './StatusChip'

interface MemberDetailsDialogProps {
  member: MemberDetails
  // The tasks of the project; the ones assigned to this participant are listed.
  tasks: Task[]
  onClose: () => void
  onSaved: () => void
}

// What the lead sees about a participant; only the responsibilities are edited here.
export function MemberDetailsDialog({
  member,
  tasks,
  onClose,
  onSaved,
}: MemberDetailsDialogProps) {
  const [responsibilities, setResponsibilities] = useState(member.responsibilities)
  const [message, setMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)
  const ownTasks = tasks.filter((task) => task.assignee?.id === member.user.id)
  // The name above already carries the username.
  const description = [member.user.position, member.user.email].filter(Boolean)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setMessage('')
    setFieldErrors({})
    try {
      await api.updateMember(member.project_id, member.id, { responsibilities })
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
      <DialogTitle>{messages.members.details}</DialogTitle>
      <Box component="form" onSubmit={handleSubmit} noValidate>
        <DialogContent>
          <Stack spacing={2}>
            {message && <Alert severity="error">{message}</Alert>}
            <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
              <Typography variant="h6" component="p">
                {nameWithUsername(member.user)}
              </Typography>
              <RoleChip role={member.role} />
              <MemberStatusChip status={member.status} />
            </Stack>
            {description.length > 0 && (
              <Typography color="text.secondary">
                {description.join(' · ')}
              </Typography>
            )}
            <Divider />
            <TextField
              label={messages.members.responsibilities}
              value={responsibilities}
              onChange={(event) => setResponsibilities(event.target.value)}
              multiline
              minRows={3}
              fullWidth
              error={Boolean(fieldErrors.responsibilities)}
              helperText={fieldErrors.responsibilities}
            />
            <Divider />
            <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap', rowGap: 0.5 }}>
              <Typography color="text.secondary">
                {fill(messages.members.tasksCount, {
                  count: String(member.task_count),
                })}
              </Typography>
              <Typography color="text.secondary">
                {fill(messages.members.doneTasks, {
                  count: String(member.done_tasks),
                })}
              </Typography>
            </Stack>
            <ProjectProgress progress={member.progress} />
            {/* Without tasks the moment is the day they were added. */}
            <Typography color="text.secondary">
              {fill(
                member.task_count === 0
                  ? messages.members.addedOn
                  : messages.members.lastTaskChange,
                { date: formatMoment(member.last_activity_at) },
              )}
            </Typography>
            <Divider />
            {ownTasks.length === 0 ? (
              <Typography color="text.secondary">
                {messages.members.noTasks}
              </Typography>
            ) : (
              <List disablePadding>
                {ownTasks.map((task) => (
                  <ListItem
                    key={task.id}
                    disableGutters
                    secondaryAction={<StatusChip status={task.status} />}
                  >
                    <ListItemText primary={task.title} />
                  </ListItem>
                ))}
              </List>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} color="inherit">
            {messages.common.cancel}
          </Button>
          <Button
            type="submit"
            variant="contained"
            disabled={submitting || responsibilities === member.responsibilities}
          >
            {messages.common.save}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  )
}
