import {
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Stack,
  Typography,
} from '@mui/material'
import type { Task } from '../api/types'
import { formatDate } from '../format'
import { messages } from '../messages'
import { fullName } from '../user'
import { StatusChip } from './StatusChip'

interface TaskDetailsDialogProps {
  task: Task
  onClose: () => void
}

// What a task says about itself; for reading only.
export function TaskDetailsDialog({ task, onClose }: TaskDetailsDialogProps) {
  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{messages.tasks.details}</DialogTitle>
      <DialogContent>
        <Stack spacing={2}>
          <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
            <Typography variant="h6" component="p">
              {task.title}
            </Typography>
            <StatusChip status={task.status} />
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
          <Typography color="text.secondary">
            {`${messages.tasks.assignee}: ${
              task.assignee ? fullName(task.assignee) : messages.tasks.noAssignee
            }`}
          </Typography>
          {task.due_date && (
            <Typography color="text.secondary">
              {`${messages.tasks.dueDate}: ${formatDate(task.due_date)}`}
            </Typography>
          )}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} variant="contained" autoFocus>
          {messages.common.close}
        </Button>
      </DialogActions>
    </Dialog>
  )
}
