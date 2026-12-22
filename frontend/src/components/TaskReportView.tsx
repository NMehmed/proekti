import { Stack, Typography } from '@mui/material'
import type { Task } from '../api/types'
import { messages } from '../messages'

// The assignee's account of how the task was done, for everybody else to read.
export function TaskReportView({ task }: { task: Task }) {
  return (
    <Stack spacing={0.5}>
      <Typography sx={{ fontWeight: 'medium' }}>
        {messages.tasks.report.label}
      </Typography>
      {task.report ? (
        // The report keeps the line breaks it was written with.
        <Typography sx={{ whiteSpace: 'pre-wrap' }}>{task.report}</Typography>
      ) : (
        <Typography color="text.secondary">
          {messages.tasks.report.none}
        </Typography>
      )}
    </Stack>
  )
}
