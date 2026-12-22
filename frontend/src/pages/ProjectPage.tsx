import { useCallback, useState } from 'react'
import {
  Alert,
  Avatar,
  Box,
  Button,
  Card,
  CardContent,
  CardHeader,
  Divider,
  List,
  ListItem,
  ListItemAvatar,
  ListItemText,
  Stack,
  Typography,
} from '@mui/material'
import Add from '@mui/icons-material/Add'
import ArrowBack from '@mui/icons-material/ArrowBack'
import PersonAdd from '@mui/icons-material/PersonAdd'
import { Link as RouterLink, useParams } from 'react-router-dom'
import * as api from '../api/endpoints'
import type { User } from '../api/types'
import { useLoad } from '../api/useLoad'
import { useAuth } from '../auth/authContext'
import { MemberAddDialog } from '../components/MemberAddDialog'
import { PageLoader } from '../components/PageLoader'
import { RoleChip } from '../components/RoleChip'
import { StatusChip } from '../components/StatusChip'
import { TaskCreateDialog } from '../components/TaskCreateDialog'
import { formatDate } from '../format'
import { fill, messages } from '../messages'

function displayName(user: User, currentUser: User | null): string {
  return currentUser?.id === user.id
    ? `${user.username} ${messages.members.you}`
    : user.username
}

export function ProjectPage() {
  const { projectId } = useParams()
  const { user } = useAuth()
  const id = Number(projectId)
  const [addingMember, setAddingMember] = useState(false)
  const [creatingTask, setCreatingTask] = useState(false)

  const loadProject = useCallback(
    () =>
      Promise.all([
        api.getProject(id),
        api.listMembers(id),
        api.listTasks(id),
      ]),
    [id],
  )
  const { data, error, reload } = useLoad(loadProject, String(id))

  const project = data?.[0]
  const members = data?.[1]
  const tasks = data?.[2]
  // A lead who is not in the project may look, but not act: the role is null then.
  const canManageMembers = project?.role === 'owner' || project?.role === 'admin'
  const canAddTasks =
    project !== undefined &&
    project.role !== null &&
    project.role !== 'viewer'

  return (
    <Stack spacing={3}>
      <Box>
        <Button
          component={RouterLink}
          to="/"
          startIcon={<ArrowBack />}
          sx={{ mb: 1 }}
        >
          {messages.projects.title}
        </Button>
        {project && (
          <>
            <Stack
              direction="row"
              spacing={1.5}
              sx={{ alignItems: 'center', flexWrap: 'wrap', rowGap: 0.5 }}
            >
              <Typography variant="h4" component="h1">
                {project.name}
              </Typography>
              {project.role !== null && <RoleChip role={project.role} />}
            </Stack>
            <Typography color="text.secondary" sx={{ mt: 0.5 }}>
              {project.lead
                ? fill(messages.projects.lead, { name: project.lead.username })
                : messages.projects.noLead}
            </Typography>
            {project.description && (
              <Typography
                color="text.secondary"
                sx={{ mt: 1, whiteSpace: 'pre-line' }}
              >
                {project.description}
              </Typography>
            )}
            <Typography color="text.secondary" sx={{ mt: 0.5 }}>
              {fill(messages.projects.dueOn, {
                date: formatDate(project.due_date),
              })}
            </Typography>
          </>
        )}
      </Box>

      {error && (
        <Alert
          severity="error"
          action={
            <Button color="inherit" size="small" onClick={reload}>
              {messages.common.retry}
            </Button>
          }
        >
          {error}
        </Alert>
      )}
      {!data && !error && <PageLoader />}

      {project && members && tasks && (
        <Box
          sx={{
            display: 'grid',
            gap: 3,
            gridTemplateColumns: { md: '5fr 7fr' },
            alignItems: 'start',
          }}
        >
          <Card>
            <CardHeader
              title={messages.members.title}
              action={
                canManageMembers && (
                  <Button
                    startIcon={<PersonAdd />}
                    onClick={() => setAddingMember(true)}
                  >
                    {messages.members.add}
                  </Button>
                )
              }
            />
            <Divider />
            {members.length === 0 ? (
              <CardContent>
                <Typography color="text.secondary">
                  {messages.members.empty}
                </Typography>
              </CardContent>
            ) : (
              <List>
                {members.map((member) => (
                  <ListItem
                    key={member.id}
                    secondaryAction={<RoleChip role={member.role} />}
                  >
                    <ListItemAvatar>
                      <Avatar>
                        {member.user.username.slice(0, 1).toUpperCase()}
                      </Avatar>
                    </ListItemAvatar>
                    <ListItemText
                      primary={displayName(member.user, user)}
                      secondary={member.user.email || undefined}
                    />
                  </ListItem>
                ))}
              </List>
            )}
          </Card>

          <Card>
            <CardHeader
              title={messages.tasks.title}
              action={
                canAddTasks && (
                  <Button
                    variant="contained"
                    startIcon={<Add />}
                    onClick={() => setCreatingTask(true)}
                  >
                    {messages.tasks.create}
                  </Button>
                )
              }
            />
            <Divider />
            {tasks.length === 0 ? (
              <CardContent>
                <Typography color="text.secondary">
                  {messages.tasks.empty}
                </Typography>
              </CardContent>
            ) : (
              <List>
                {tasks.map((task) => (
                  <ListItem
                    key={task.id}
                    alignItems="flex-start"
                    secondaryAction={<StatusChip status={task.status} />}
                  >
                    <ListItemText
                      primary={task.title}
                      secondary={
                        <>
                          {task.assignee
                            ? `${messages.tasks.assignee}: ${task.assignee.username}`
                            : messages.tasks.noAssignee}
                          {task.due_date &&
                            ` · ${messages.tasks.dueDate}: ${formatDate(task.due_date)}`}
                        </>
                      }
                    />
                  </ListItem>
                ))}
              </List>
            )}
          </Card>
        </Box>
      )}

      <MemberAddDialog
        open={addingMember}
        projectId={id}
        members={members ?? []}
        myRole={project?.role ?? 'viewer'}
        onClose={() => setAddingMember(false)}
        onAdded={reload}
      />
      <TaskCreateDialog
        open={creatingTask}
        projectId={id}
        members={members ?? []}
        onClose={() => setCreatingTask(false)}
        onCreated={reload}
      />
    </Stack>
  )
}
