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
  MenuItem,
  Stack,
  TextField,
  Typography,
} from '@mui/material'
import Add from '@mui/icons-material/Add'
import ArrowBack from '@mui/icons-material/ArrowBack'
import Delete from '@mui/icons-material/Delete'
import Edit from '@mui/icons-material/Edit'
import PersonAdd from '@mui/icons-material/PersonAdd'
import PersonRemove from '@mui/icons-material/PersonRemove'
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom'
import * as api from '../api/endpoints'
import { errorMessage } from '../api/client'
import type { Membership, ProjectStatus, User } from '../api/types'
import { useLoad } from '../api/useLoad'
import { useAuth } from '../auth/authContext'
import { MemberAddDialog } from '../components/MemberAddDialog'
import { MemberRemoveDialog } from '../components/MemberRemoveDialog'
import { PageLoader } from '../components/PageLoader'
import { ProjectDeleteDialog } from '../components/ProjectDeleteDialog'
import { ProjectEditDialog } from '../components/ProjectEditDialog'
import { ProjectProgress } from '../components/ProjectProgress'
import { ProjectStatusChips } from '../components/ProjectStatusChips'
import { RoleChip } from '../components/RoleChip'
import { StatusChip } from '../components/StatusChip'
import { TaskCreateDialog } from '../components/TaskCreateDialog'
import { formatDate, formatMoment } from '../format'
import { fill, messages } from '../messages'

const projectStatuses: ProjectStatus[] = ['active', 'paused', 'finished']

function displayName(user: User, currentUser: User | null): string {
  return currentUser?.id === user.id
    ? `${user.username} ${messages.members.you}`
    : user.username
}

export function ProjectPage() {
  const { projectId } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const id = Number(projectId)
  const [addingMember, setAddingMember] = useState(false)
  const [creatingTask, setCreatingTask] = useState(false)
  const [savingStatus, setSavingStatus] = useState(false)
  const [statusError, setStatusError] = useState('')
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  // The participant the lead is about to remove; null when nobody is.
  const [removing, setRemoving] = useState<Membership | null>(null)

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
  const canAddTasks =
    project !== undefined &&
    project.role !== null &&
    project.role !== 'viewer'
  // Only the project's own lead changes or deletes it.
  const ownsProject = project?.role === 'owner'

  async function changeStatus(status: ProjectStatus) {
    setSavingStatus(true)
    setStatusError('')
    try {
      await api.updateProjectStatus(id, { status })
      reload()
    } catch (reason) {
      setStatusError(errorMessage(reason))
    } finally {
      setSavingStatus(false)
    }
  }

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
              <ProjectStatusChips
                status={project.status}
                isOverdue={project.is_overdue}
              />
              {ownsProject && (
                <Stack
                  direction="row"
                  spacing={1.5}
                  sx={{ ml: 'auto', alignItems: 'center', flexWrap: 'wrap' }}
                >
                  <TextField
                    select
                    size="small"
                    label={messages.projects.status}
                    value={project.status}
                    onChange={(event) =>
                      changeStatus(event.target.value as ProjectStatus)
                    }
                    disabled={savingStatus}
                    sx={{ minWidth: 160 }}
                  >
                    {projectStatuses.map((status) => (
                      <MenuItem key={status} value={status}>
                        {messages.projectStatuses[status]}
                      </MenuItem>
                    ))}
                  </TextField>
                  <Button startIcon={<Edit />} onClick={() => setEditing(true)}>
                    {messages.projects.edit}
                  </Button>
                  <Button
                    color="error"
                    startIcon={<Delete />}
                    onClick={() => setDeleting(true)}
                  >
                    {messages.projects.delete}
                  </Button>
                </Stack>
              )}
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
            <Typography color="text.secondary" sx={{ mt: 0.5 }}>
              {fill(messages.projects.lastActivity, {
                date: formatMoment(project.last_activity_at),
              })}
            </Typography>
            <ProjectProgress
              progress={project.progress}
              sx={{ mt: 1.5, maxWidth: 480 }}
            />
          </>
        )}
      </Box>

      {statusError && <Alert severity="error">{statusError}</Alert>}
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
                ownsProject && (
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
                    secondaryAction={
                      <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
                        <RoleChip role={member.role} />
                        {ownsProject && member.role !== 'owner' && (
                          <Button
                            color="error"
                            size="small"
                            startIcon={<PersonRemove />}
                            onClick={() => setRemoving(member)}
                          >
                            {messages.members.remove}
                          </Button>
                        )}
                      </Stack>
                    }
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
        onClose={() => setAddingMember(false)}
        onAdded={reload}
      />
      {removing && (
        <MemberRemoveDialog
          member={removing}
          onClose={() => setRemoving(null)}
          onRemoved={reload}
        />
      )}
      <TaskCreateDialog
        open={creatingTask}
        projectId={id}
        members={members ?? []}
        onClose={() => setCreatingTask(false)}
        onCreated={reload}
      />
      {editing && project && (
        <ProjectEditDialog
          project={project}
          onClose={() => setEditing(false)}
          onSaved={reload}
        />
      )}
      {deleting && project && (
        <ProjectDeleteDialog
          project={project}
          onClose={() => setDeleting(false)}
          onDeleted={() => navigate('/')}
        />
      )}
    </Stack>
  )
}
