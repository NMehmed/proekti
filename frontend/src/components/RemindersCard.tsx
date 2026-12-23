import {
  Card,
  CardContent,
  CardHeader,
  Chip,
  Divider,
  List,
  ListItem,
  ListItemButton,
  ListItemText,
  Typography,
} from '@mui/material'
import type { ChipProps } from '@mui/material/Chip'
import type { Task } from '../api/types'
import { formatDate } from '../format'
import { fill, messages } from '../messages'

// What is said of a task here: its deadline has passed, or it is near.
const sayings: Record<'overdue' | 'soon', { color: ChipProps['color']; label: string }> =
  {
    overdue: { color: 'error', label: messages.reminders.overdue },
    soon: { color: 'warning', label: messages.reminders.soon },
  }

interface RemindersCardProps {
  // The signed-in user's tasks that are not done and whose deadline is near or
  // has passed.
  tasks: Task[]
  // Pressing a task shows what it says, as from the task list.
  onOpen: (task: Task) => void
}

// What waits for the signed-in user in this project: first the tasks whose
// deadline has passed, then those whose deadline is near, each earliest first.
export function RemindersCard({ tasks, onOpen }: RemindersCardProps) {
  const reminders = [...tasks].sort(
    (a, b) =>
      Number(b.is_overdue) - Number(a.is_overdue) ||
      (a.due_date ?? '').localeCompare(b.due_date ?? ''),
  )
  return (
    <Card>
      <CardHeader title={messages.reminders.title} />
      <Divider />
      {reminders.length === 0 ? (
        <CardContent>
          <Typography color="text.secondary">{messages.reminders.none}</Typography>
        </CardContent>
      ) : (
        <List disablePadding>
          {reminders.map((task) => {
            const saying = task.is_overdue ? sayings.overdue : sayings.soon
            return (
              <ListItem key={task.id} disableGutters>
                <ListItemButton onClick={() => onOpen(task)}>
                  <ListItemText
                    primary={task.title}
                    secondary={
                      task.due_date
                        ? fill(messages.reminders.dueOn, {
                            date: formatDate(task.due_date),
                          })
                        : undefined
                    }
                  />
                  <Chip size="small" color={saying.color} label={saying.label} />
                </ListItemButton>
              </ListItem>
            )
          })}
        </List>
      )}
    </Card>
  )
}
