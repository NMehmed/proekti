import type { ChipProps } from '@mui/material/Chip'
import type { Task } from './api/types'
import { formatMoment } from './format'
import { fill, messages } from './messages'

type Mark = { label: string; color: ChipProps['color'] }

// What anybody needs to know about the review of a task to tell its mark.
export type ReviewState = Pick<Task, 'review_requested_at' | 'review_decision'>

const marks: Record<'waiting' | 'approved' | 'returned', Mark> = {
  waiting: { label: messages.tasks.filters.review, color: 'info' },
  approved: { label: messages.tasks.approvedChip, color: 'success' },
  returned: { label: messages.tasks.returnedChip, color: 'warning' },
}

// What the review of a task has come to; a mark stays only while it holds.
export function reviewMarkOf(task: ReviewState): Mark | null {
  if (task.review_requested_at) return marks.waiting
  if (task.review_decision) return marks[task.review_decision]
  return null
}

// One line on what the review of a task has come to; nothing while there is none.
export function taskReviewLine(task: Task): string {
  const decided = task.review_decided_at
  if (task.review_requested_at) {
    return fill(messages.tasks.sentForReviewOn, {
      moment: formatMoment(task.review_requested_at),
    })
  }
  if (task.review_decision === 'approved' && decided) {
    return fill(messages.tasks.approvedOn, { moment: formatMoment(decided) })
  }
  if (task.review_decision === 'returned' && decided) {
    return fill(messages.tasks.returnedOn, { moment: formatMoment(decided) })
  }
  return ''
}
