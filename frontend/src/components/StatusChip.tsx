import Chip from '@mui/material/Chip'
import type { ChipProps } from '@mui/material/Chip'
import type { TaskStatus } from '../api/types'
import { messages } from '../messages'

const statusColor: Record<TaskStatus, ChipProps['color']> = {
  todo: 'default',
  in_progress: 'warning',
  done: 'success',
}

export function StatusChip({ status }: { status: TaskStatus }) {
  return (
    <Chip size="small" color={statusColor[status]} label={messages.statuses[status]} />
  )
}
