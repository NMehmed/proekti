import Chip from '@mui/material/Chip'
import type { ChipProps } from '@mui/material/Chip'
import type { CheckpointStatus } from '../api/types'
import { messages } from '../messages'

const statusColor: Record<CheckpointStatus, ChipProps['color']> = {
  unfinished: 'default',
  finished: 'success',
  overdue: 'error',
}

// What the lead says about a checkpoint; the calendar never says it for them.
export function CheckpointStatusChip({ status }: { status: CheckpointStatus }) {
  return (
    <Chip
      size="small"
      color={statusColor[status]}
      label={messages.checkpoints.statuses[status]}
    />
  )
}
