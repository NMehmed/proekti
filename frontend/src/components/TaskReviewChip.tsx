import Chip from '@mui/material/Chip'
import type { ReviewState } from '../taskReview'
import { reviewMarkOf } from '../taskReview'

// Stands on a task that waits for the lead, or that the lead has decided about.
export function TaskReviewChip({ task }: { task: ReviewState }) {
  const mark = reviewMarkOf(task)
  if (!mark) return null
  return <Chip size="small" color={mark.color} variant="outlined" label={mark.label} />
}
