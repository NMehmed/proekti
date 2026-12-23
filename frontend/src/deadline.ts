import type { ChipProps } from '@mui/material/Chip'
import type { Task } from './api/types'
import { messages } from './messages'

type Mark = { label: string; color: ChipProps['color'] }

// What anybody needs to know about a task to tell whether its deadline waits.
export type DeadlineState = Pick<Task, 'is_overdue' | 'is_due_soon'>

const marks: Record<'overdue' | 'soon', Mark> = {
  overdue: { label: messages.reminders.overdue, color: 'error' },
  soon: { label: messages.reminders.soon, color: 'warning' },
}

// Whether the deadline of a task waits: it has passed, or it is near.
export function deadlineMarkOf(task: DeadlineState): Mark | null {
  if (task.is_overdue) return marks.overdue
  if (task.is_due_soon) return marks.soon
  return null
}

// A number of days as said in Bulgarian: "1 ден", "2 дни", "21 ден", "22 дни".
export function countDays(days: number): string {
  const word =
    days % 10 === 1 && days % 100 !== 11
      ? messages.reminders.day
      : messages.reminders.days
  return `${days} ${word}`
}
