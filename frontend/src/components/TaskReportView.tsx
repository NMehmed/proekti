import { Stack, Typography } from '@mui/material'
import type { Task } from '../api/types'
import { fill, messages } from '../messages'
import { nameWithUsername } from '../user'

// The assignee's account of how the task was done, for everybody else to read.
export function TaskReportView({ task }: { task: Task }) {
  const { report_by: author, assignee } = task
  // A report stays with the one who wrote it when the task changes hands.
  const otherAuthor = task.report && author && author.id !== assignee?.id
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
      {otherAuthor && (
        <Typography variant="body2" color="text.secondary">
          {fill(messages.tasks.report.author, {
            name: nameWithUsername(author),
          })}
        </Typography>
      )}
    </Stack>
  )
}
