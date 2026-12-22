import Chip from '@mui/material/Chip'
import type { Task } from '../api/types'
import { reviewMarkOf } from '../taskReview'

// Stands on a task that waits for the lead, or that the lead has decided about.
export function TaskReviewChip({ task }: { task: Task }) {
  const mark = reviewMarkOf(task)
  if (!mark) return null
  return <Chip size="small" color={mark.color} variant="outlined" label={mark.label} />
}
