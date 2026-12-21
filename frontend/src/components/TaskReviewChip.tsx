import Chip from '@mui/material/Chip'
import { messages } from '../messages'

// Stands on a task that its assignee has sent to the lead and that waits there.
export function TaskReviewChip() {
  return (
    <Chip
      size="small"
      color="info"
      variant="outlined"
      label={messages.tasks.filters.review}
    />
  )
}
