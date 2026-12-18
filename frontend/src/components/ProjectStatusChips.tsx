import Chip from '@mui/material/Chip'
import type { ChipProps } from '@mui/material/Chip'
import Stack from '@mui/material/Stack'
import type { ProjectStatus } from '../api/types'
import { messages } from '../messages'

const statusColor: Record<ProjectStatus, ChipProps['color']> = {
  active: 'primary',
  paused: 'warning',
  finished: 'success',
}

// The project's status and, once the deadline has passed, "overdue" next to it.
export function ProjectStatusChips({
  status,
  isOverdue,
}: {
  status: ProjectStatus
  isOverdue: boolean
}) {
  return (
    <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', rowGap: 0.5 }}>
      <Chip
        size="small"
        color={statusColor[status]}
        label={messages.projectStatuses[status]}
      />
      {isOverdue && (
        <Chip
          size="small"
          color="error"
          variant="outlined"
          label={messages.projects.overdue}
        />
      )}
    </Stack>
  )
}
