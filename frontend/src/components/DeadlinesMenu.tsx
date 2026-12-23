import { useEffect, useState, type MouseEvent } from 'react'
import {
  Badge,
  Chip,
  Divider,
  IconButton,
  ListItem,
  Menu,
  MenuItem,
  Typography,
} from '@mui/material'
import Notifications from '@mui/icons-material/Notifications'
import { useNavigate } from 'react-router-dom'
import * as api from '../api/endpoints'
import { useLoad } from '../api/useLoad'
import type { WaitingTask } from '../api/types'
import { useAuth } from '../auth/authContext'
import { countDays, deadlineMarkOf } from '../deadline'
import { formatDate } from '../format'
import { fill, messages } from '../messages'

// The bell in the top bar: how many of the signed-in user's tasks wait in all
// the projects, and the list of them. It stays until the tasks are finished.
export function DeadlinesMenu() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [anchor, setAnchor] = useState<HTMLElement | null>(null)
  const { data, reload } = useLoad(
    api.listWaitingTasks,
    user ? String(user.id) : null,
  )
  // The pages of the projects say so when they have changed a task.
  useEffect(() => {
    window.addEventListener(api.TASKS_CHANGED_EVENT, reload)
    return () => window.removeEventListener(api.TASKS_CHANGED_EVENT, reload)
  }, [reload])
  const waiting = data ?? []

  function closeMenu() {
    setAnchor(null)
  }

  // The page of the task's project opens it; it comes along, so that the
  // window does not have to wait for the page.
  function openTask(task: WaitingTask) {
    closeMenu()
    navigate(`/projects/${task.project_id}`, { state: { task } })
  }

  return (
    <>
      <IconButton
        id="deadlines-menu-button"
        onClick={(event: MouseEvent<HTMLElement>) => setAnchor(event.currentTarget)}
        color="inherit"
        aria-label={messages.reminders.title}
        aria-haspopup="menu"
        sx={{ mr: 1 }}
      >
        <Badge badgeContent={waiting.length} color="error" max={99}>
          <Notifications />
        </Badge>
      </IconButton>
      <Menu
        anchorEl={anchor}
        open={anchor !== null}
        onClose={closeMenu}
        aria-labelledby="deadlines-menu-button"
        // Wide enough for a task's name and its project, never wider than the page.
        slotProps={{ paper: { sx: { width: 360, maxWidth: 'calc(100vw - 32px)' } } }}
      >
        <ListItem sx={{ pt: 1.5, pb: 1 }}>
          <Typography variant="subtitle1" sx={{ fontWeight: 'medium' }}>
            {messages.reminders.title}
          </Typography>
        </ListItem>
        <Divider />
        {waiting.length === 0 ? (
          <ListItem>
            <Typography color="text.secondary">{messages.reminders.none}</Typography>
          </ListItem>
        ) : (
          waiting.map((task) => {
            const mark = deadlineMarkOf(task)
            return (
              <MenuItem
                key={task.id}
                onClick={() => openTask(task)}
                // The name and its mark share the first line; what is said of it
                // runs along the whole row beneath.
                sx={{
                  display: 'grid',
                  gridTemplateColumns: '1fr auto',
                  columnGap: 1.5,
                  rowGap: 0.25,
                  alignItems: 'center',
                  whiteSpace: 'normal',
                }}
              >
                <Typography noWrap sx={{ gridColumn: 1, gridRow: 1 }}>
                  {task.title}
                </Typography>
                {mark && (
                  <Chip
                    size="small"
                    color={mark.color}
                    label={mark.label}
                    sx={{ gridColumn: 2, gridRow: 1 }}
                  />
                )}
                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{ gridColumn: '1 / -1', gridRow: 2 }}
                >
                  {task.due_date
                    ? `${task.project_name} · ${fill(messages.reminders.dueOn, {
                        date: formatDate(task.due_date),
                      })}`
                    : task.project_name}
                </Typography>
                {task.is_overdue && (
                  <Typography
                    variant="body2"
                    color="error"
                    sx={{ gridColumn: '1 / -1', gridRow: 3 }}
                  >
                    {fill(messages.reminders.overdueFor, {
                      count: countDays(task.days_overdue),
                    })}
                  </Typography>
                )}
              </MenuItem>
            )
          })
        )}
      </Menu>
    </>
  )
}
