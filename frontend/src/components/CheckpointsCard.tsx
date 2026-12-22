import { Fragment } from 'react'
import {
  Box,
  Button,
  Card,
  CardContent,
  CardHeader,
  Chip,
  Divider,
  LinearProgress,
  List,
  ListItem,
  Stack,
  Typography,
} from '@mui/material'
import Add from '@mui/icons-material/Add'
import Delete from '@mui/icons-material/Delete'
import Edit from '@mui/icons-material/Edit'
import type { ChipProps } from '@mui/material/Chip'
import type { Checkpoint, CheckpointTask, TaskStatus } from '../api/types'
import { formatDate } from '../format'
import { fill, messages } from '../messages'
import { nameWithUsername } from '../user'
import { CheckpointStatusChip } from './CheckpointStatusChip'

const taskColor: Record<TaskStatus, ChipProps['color']> = {
  todo: 'default',
  in_progress: 'warning',
  done: 'success',
}

// A task that belongs to the checkpoint; pressing it opens the task.
function LinkedTask({
  task,
  onOpen,
}: {
  task: CheckpointTask
  onOpen: (taskId: number) => void
}) {
  return (
    <Chip
      size="small"
      variant="outlined"
      color={taskColor[task.status]}
      label={`${task.title} · ${messages.statuses[task.status]}`}
      onClick={() => onOpen(task.id)}
    />
  )
}

// One stage of the project: what the lead has said about it, and its tasks.
function CheckpointRow({
  checkpoint,
  canManage,
  onChange,
  onDelete,
  onOpenTask,
}: {
  checkpoint: Checkpoint
  canManage: boolean
  onChange: (checkpoint: Checkpoint) => void
  onDelete: (checkpoint: Checkpoint) => void
  onOpenTask: (taskId: number) => void
}) {
  // The date is shown as it is: a passed one says nothing by itself, except in
  // passing for a stage that is not finished. It is no status; that is the lead's word.
  const facts = [
    `${messages.checkpoints.responsible}: ${
      checkpoint.responsible
        ? nameWithUsername(checkpoint.responsible)
        : messages.checkpoints.noResponsible
    }`,
    `${messages.checkpoints.dueDate}: ${
      checkpoint.due_date
        ? formatDate(checkpoint.due_date)
        : messages.checkpoints.noDueDate
    }`,
    ...(checkpoint.is_past_due && checkpoint.status === 'unfinished'
      ? [messages.checkpoints.pastDue]
      : []),
  ].join(' · ')
  return (
    <ListItem disableGutters sx={{ display: 'block', px: 2, py: 1.5 }}>
      <Stack spacing={1}>
        <Stack
          direction="row"
          spacing={1.5}
          sx={{ alignItems: 'center', flexWrap: 'wrap', rowGap: 0.5 }}
        >
          <Typography sx={{ fontWeight: 'medium' }}>{checkpoint.title}</Typography>
          <CheckpointStatusChip status={checkpoint.status} />
          {/* Only the project's own lead changes a checkpoint. */}
          {canManage && (
            <Stack direction="row" spacing={1} sx={{ ml: 'auto' }}>
              <Button
                size="small"
                startIcon={<Edit />}
                onClick={() => onChange(checkpoint)}
              >
                {messages.checkpoints.change}
              </Button>
              <Button
                size="small"
                color="error"
                startIcon={<Delete />}
                onClick={() => onDelete(checkpoint)}
              >
                {messages.checkpoints.delete}
              </Button>
            </Stack>
          )}
        </Stack>
        <Typography variant="body2" color="text.secondary">
          {facts}
        </Typography>
        {/* The expected result keeps the line breaks it was written with. */}
        {checkpoint.expected_result && (
          <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>
            {`${messages.checkpoints.expectedResult}: ${checkpoint.expected_result}`}
          </Typography>
        )}
        {checkpoint.tasks.length === 0 ? (
          <Typography variant="body2" color="text.secondary">
            {messages.checkpoints.noTasks}
          </Typography>
        ) : (
          <>
            <Box sx={{ maxWidth: 360 }}>
              <LinearProgress variant="determinate" value={checkpoint.progress} />
              <Typography
                variant="caption"
                color="text.secondary"
                sx={{ display: 'block', mt: 0.5 }}
              >
                {fill(messages.checkpoints.progress, {
                  done: String(checkpoint.done_tasks),
                  total: String(checkpoint.tasks.length),
                })}
              </Typography>
            </Box>
            <Stack
              direction="row"
              spacing={1}
              sx={{ alignItems: 'center', flexWrap: 'wrap', rowGap: 0.5 }}
            >
              <Typography variant="body2" color="text.secondary">
                {`${messages.checkpoints.tasks}:`}
              </Typography>
              {checkpoint.tasks.map((task) => (
                <LinkedTask key={task.id} task={task} onOpen={onOpenTask} />
              ))}
            </Stack>
          </>
        )}
      </Stack>
    </ListItem>
  )
}

interface CheckpointsCardProps {
  checkpoints: Checkpoint[]
  // Whether this user is the project's own lead, who makes and changes them.
  canManage: boolean
  onCreate: () => void
  onChange: (checkpoint: Checkpoint) => void
  onDelete: (checkpoint: Checkpoint) => void
  onOpenTask: (taskId: number) => void
}

// The stages of the project in the order of their deadlines, for everybody
// who sees the project to read.
export function CheckpointsCard({
  checkpoints,
  canManage,
  onCreate,
  onChange,
  onDelete,
  onOpenTask,
}: CheckpointsCardProps) {
  return (
    <Card>
      <CardHeader
        title={messages.checkpoints.title}
        // The actions drop under the title when the card is too narrow for both.
        sx={{ flexWrap: 'wrap', rowGap: 1, '& .MuiCardHeader-action': { m: 0 } }}
        action={
          canManage && (
            <Button variant="contained" startIcon={<Add />} onClick={onCreate}>
              {messages.checkpoints.create}
            </Button>
          )
        }
      />
      <Divider />
      {checkpoints.length === 0 ? (
        <CardContent>
          <Typography color="text.secondary">
            {messages.checkpoints.empty}
          </Typography>
        </CardContent>
      ) : (
        <List disablePadding>
          {checkpoints.map((checkpoint, index) => (
            <Fragment key={checkpoint.id}>
              {index > 0 && <Divider component="li" />}
              <CheckpointRow
                checkpoint={checkpoint}
                canManage={canManage}
                onChange={onChange}
                onDelete={onDelete}
                onOpenTask={onOpenTask}
              />
            </Fragment>
          ))}
        </List>
      )}
    </Card>
  )
}
