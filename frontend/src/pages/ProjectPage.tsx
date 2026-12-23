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
  ListItemButton,
  ListItemText,
  MenuItem,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from '@mui/material'
import Add from '@mui/icons-material/Add'
import ArrowBack from '@mui/icons-material/ArrowBack'
import Delete from '@mui/icons-material/Delete'
import Edit from '@mui/icons-material/Edit'
import PersonAdd from '@mui/icons-material/PersonAdd'
import PersonRemove from '@mui/icons-material/PersonRemove'
import { Link as RouterLink, useLocation, useNavigate, useParams } from 'react-router-dom'
import * as api from '../api/endpoints'
import { errorMessage } from '../api/client'
import type {
  BudgetItem,
  Checkpoint,
  MemberDetails,
  MemberStatus,
  Membership,
  ProjectDocument,
  ProjectStatus,
  Task,
  User,
} from '../api/types'
import { useLoad } from '../api/useLoad'
import { useAuth } from '../auth/authContext'
import { BudgetCard } from '../components/BudgetCard'
import { BudgetItemDeleteDialog } from '../components/BudgetItemDeleteDialog'
import { BudgetItemDialog } from '../components/BudgetItemDialog'
import { CheckpointDeleteDialog } from '../components/CheckpointDeleteDialog'
import { CheckpointDialog } from '../components/CheckpointDialog'
import { CheckpointsCard } from '../components/CheckpointsCard'
import { DocumentDeleteDialog } from '../components/DocumentDeleteDialog'
import { DocumentUploadDialog } from '../components/DocumentUploadDialog'
import { DocumentVersionDialog } from '../components/DocumentVersionDialog'
import { DocumentVersionsDialog } from '../components/DocumentVersionsDialog'
import { DocumentsCard } from '../components/DocumentsCard'
import { MemberAddDialog } from '../components/MemberAddDialog'
import { MemberDetailsDialog } from '../components/MemberDetailsDialog'
import { MemberRemoveDialog } from '../components/MemberRemoveDialog'
import { MemberStatusChip } from '../components/MemberStatusChip'
import { PageLoader } from '../components/PageLoader'
import { ProjectBudgetDialog } from '../components/ProjectBudgetDialog'
import { ProjectDeleteDialog } from '../components/ProjectDeleteDialog'
import { ProjectEditDialog } from '../components/ProjectEditDialog'
import { ProjectHistory } from '../components/ProjectHistory'
import { ProjectProgress } from '../components/ProjectProgress'
import { ProjectReports } from '../components/ProjectReports'
import { ProjectStatusChips } from '../components/ProjectStatusChips'
import { RemindersCard } from '../components/RemindersCard'
import { RoleChip } from '../components/RoleChip'
import { StatusChip } from '../components/StatusChip'
import { TaskCreateDialog } from '../components/TaskCreateDialog'
import { TaskDetailsDialog } from '../components/TaskDetailsDialog'
import { TaskEditDialog } from '../components/TaskEditDialog'
import { TaskReviewChip } from '../components/TaskReviewChip'
import { formatDate, formatMoment } from '../format'
import { fill, messages } from '../messages'
import { fullName, nameWithUsername } from '../user'

const projectStatuses: ProjectStatus[] = ['active', 'paused', 'finished']
const memberStatuses: MemberStatus[] = ['active', 'inactive']

// "mine" leaves only the tasks given to the signed-in user, "review" only those
// that wait for the lead.
type TaskFilter = 'all' | 'mine' | 'review'

// In the order the filters are offered.
const taskFilters: TaskFilter[] = ['all', 'mine', 'review']

const taskFilterLabels: Record<TaskFilter, string> = messages.tasks.filters

function displayName(user: User, currentUser: User | null): string {
  return currentUser?.id === user.id
    ? `${fullName(user)} ${messages.members.you}`
    : nameWithUsername(user)
}

// The avatar and the two lines of text of a participant's row.
function MemberSummary({
  member,
  currentUser,
}: {
  member: MemberDetails
  currentUser: User | null
}) {
  return (
    <>
      <ListItemAvatar>
        <Avatar>{fullName(member.user).slice(0, 1).toUpperCase()}</Avatar>
      </ListItemAvatar>
      <ListItemText
        primary={displayName(member.user, currentUser)}
        secondary={
          [member.user.position, member.user.email].filter(Boolean).join(' · ') ||
          undefined
        }
        // A long address is cut short instead of running under the chips.
        slotProps={{ secondary: { noWrap: true } }}
      />
    </>
  )
}

export function ProjectPage() {
  const { projectId } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const id = Number(projectId)
  const [addingMember, setAddingMember] = useState(false)
  const [creatingTask, setCreatingTask] = useState(false)
  const [savingStatus, setSavingStatus] = useState(false)
  const [statusError, setStatusError] = useState('')
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  // True while the lead says what is foreseen to be spent.
  const [changingBudget, setChangingBudget] = useState(false)
  // True while a line of the budget is being added; the others are the line
  // being changed and the one about to be deleted.
  const [addingItem, setAddingItem] = useState(false)
  const [editingItem, setEditingItem] = useState<BudgetItem | null>(null)
  const [deletingItem, setDeletingItem] = useState<BudgetItem | null>(null)
  // True while the lead is making a new checkpoint; the others are the
  // checkpoint being changed and the one about to be deleted.
  const [creatingCheckpoint, setCreatingCheckpoint] = useState(false)
  const [editingCheckpoint, setEditingCheckpoint] = useState<Checkpoint | null>(null)
  const [deletingCheckpoint, setDeletingCheckpoint] = useState<Checkpoint | null>(null)
  // True while a document is being uploaded; the others are the one about to
  // be deleted, the one getting a newer version and the one whose versions
  // are being read.
  const [uploadingDocument, setUploadingDocument] = useState(false)
  const [deletingDocument, setDeletingDocument] = useState<ProjectDocument | null>(null)
  const [versioningDocument, setVersioningDocument] = useState<ProjectDocument | null>(null)
  const [versionsDocument, setVersionsDocument] = useState<ProjectDocument | null>(null)
  // The participant the lead is about to remove; null when nobody is.
  const [removing, setRemoving] = useState<Membership | null>(null)
  // The participant whose details the lead is looking at; null when nobody is.
  const [viewing, setViewing] = useState<MemberDetails | null>(null)
  // The task somebody is reading; null when none is.
  const [viewingTask, setViewingTask] = useState<Task | null>(null)
  const [taskFilter, setTaskFilter] = useState<TaskFilter>('all')
  const [savingMyStatus, setSavingMyStatus] = useState(false)

  const loadProject = useCallback(
    () =>
      Promise.all([
        api.getProject(id),
        api.listMembers(id),
        api.listTasks(id),
        api.listCheckpoints(id),
        api.listHistory(id),
        api.listBudget(id),
        api.listDocuments(id),
      ]),
    [id],
  )
  const { data, error, reload } = useLoad(loadProject, String(id))
  // The overview of the reports is asked for only by a project lead, since the
  // server refuses it to everybody else.
  const loadReports = useCallback(() => api.listReports(id), [id])
  const { data: reports, error: reportsError, reload: reloadReports } = useLoad(
    loadReports,
    user?.is_project_lead ? String(id) : null,
  )

  const project = data?.[0]
  const members = data?.[1]
  const tasks = data?.[2]
  const checkpoints = data?.[3]
  const actions = data?.[4]
  const budget = data?.[5]
  const documents = data?.[6]
  // Only the project's own lead changes or deletes it and hands out its tasks.
  // A lead who is not in the project may look, but not act: the role is null then.
  const ownsProject = project?.role === 'owner'
  const myMembership = members?.find((member) => member.user.id === user?.id)
  // "Mine" means something only for somebody who is in the project, and what
  // waits for a review only for its lead.
  const offeredTaskFilters = taskFilters.filter(
    (option) =>
      option === 'all' ||
      (option === 'mine' && Boolean(myMembership)) ||
      (option === 'review' && ownsProject),
  )
  const shownTasks = tasks?.filter((task) => {
    if (taskFilter === 'mine') return task.assignee?.id === user?.id
    if (taskFilter === 'review') return task.review_requested_at !== null
    return true
  })
  // What waits for the signed-in user: their tasks that are not done and whose
  // deadline is near or has passed. Somebody only looking in has none.
  const myReminders = tasks?.filter(
    (task) =>
      task.assignee?.id === user?.id &&
      task.due_date !== null &&
      (task.is_overdue || task.is_due_soon),
  )

  // The task the top bar sent for is opened once the project is known, so that
  // the right window opens for whoever looks at it.
  const sentTask = (location.state as { task?: Task } | null)?.task ?? null
  const taskShown = viewingTask ?? (project ? sentTask : null)

  // Called after anything changed: it may show in the overview of the reports
  // too, and the top bar counts the tasks anew.
  function reloadAll() {
    reload()
    reloadReports()
    api.tasksChanged()
  }

  // The page keeps a sent task itself once something is done with it, and does
  // not open it again once its window is closed.
  function forgetSentTask() {
    if (sentTask) navigate(location.pathname, { replace: true, state: null })
  }

  function closeTask() {
    setViewingTask(null)
    forgetSentTask()
  }

  function taskSaved() {
    if (taskShown) setViewingTask(taskShown)
    forgetSentTask()
    reloadAll()
  }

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

  // Each participant picks their own status, so that the others see it.
  async function changeMyStatus(status: MemberStatus) {
    if (!myMembership) return
    setSavingMyStatus(true)
    setStatusError('')
    try {
      await api.updateMember(id, myMembership.id, { status })
      reload()
    } catch (reason) {
      setStatusError(errorMessage(reason))
    } finally {
      setSavingMyStatus(false)
    }
  }

  // A task pressed on a checkpoint or on the reports is read in its window,
  // as from the task list.
  function openTask(taskId: number) {
    const task = tasks?.find((candidate) => candidate.id === taskId)
    if (task) setViewingTask(task)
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
                ? fill(messages.projects.lead, {
                    name: nameWithUsername(project.lead),
                  })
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

      {/* Reminders are for whoever is in the project, and only about their own tasks. */}
      {project && myReminders && project.role !== null && (
        <RemindersCard tasks={myReminders} onOpen={setViewingTask} />
      )}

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
              // The actions drop under the title when the card is too narrow for both.
              sx={{ flexWrap: 'wrap', rowGap: 1, '& .MuiCardHeader-action': { m: 0 } }}
              action={
                <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
                  {myMembership && (
                    <TextField
                      select
                      size="small"
                      label={messages.members.myStatus}
                      value={myMembership.status}
                      onChange={(event) =>
                        changeMyStatus(event.target.value as MemberStatus)
                      }
                      disabled={savingMyStatus}
                      sx={{ minWidth: 150 }}
                    >
                      {memberStatuses.map((status) => (
                        <MenuItem key={status} value={status}>
                          {messages.members.statuses[status]}
                        </MenuItem>
                      ))}
                    </TextField>
                  )}
                  {ownsProject && (
                    <Button
                      startIcon={<PersonAdd />}
                      onClick={() => setAddingMember(true)}
                    >
                      {messages.members.add}
                    </Button>
                  )}
                </Stack>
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
                {members.map((member) => {
                  const removable = ownsProject && member.role !== 'owner'
                  return (
                    <ListItem
                      key={member.id}
                      // The lead opens a participant's details by pressing their row.
                      disableGutters={ownsProject}
                      sx={{ gap: 1.5, pr: 0, ...(ownsProject && { pl: 0 }) }}
                    >
                      {ownsProject ? (
                        <ListItemButton
                          onClick={() => setViewing(member)}
                          sx={{ flex: '1 1 auto', minWidth: 0, pr: 0 }}
                        >
                          <MemberSummary member={member} currentUser={user} />
                        </ListItemButton>
                      ) : (
                        <Box sx={{ flex: '1 1 auto', minWidth: 0 }}>
                          <MemberSummary member={member} currentUser={user} />
                        </Box>
                      )}
                      <Stack spacing={0.5} sx={{ alignItems: 'flex-end' }}>
                        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                          <RoleChip role={member.role} />
                          <MemberStatusChip status={member.status} />
                        </Stack>
                        {removable && (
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
                    </ListItem>
                  )
                })}
              </List>
            )}
          </Card>

          <Card>
            <CardHeader
              title={messages.tasks.title}
              action={
                ownsProject && (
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
              <>
                {offeredTaskFilters.length > 1 && (
                  <Box sx={{ px: 2, pt: 1.5 }}>
                    <ToggleButtonGroup
                      exclusive
                      size="small"
                      value={taskFilter}
                      onChange={(_event, chosen: TaskFilter | null) => {
                        // Clicking the chosen filter again clears the choice, so it is kept.
                        if (chosen !== null) setTaskFilter(chosen)
                      }}
                      aria-label={messages.tasks.filterLabel}
                    >
                      {offeredTaskFilters.map((option) => (
                        <ToggleButton key={option} value={option}>
                          {taskFilterLabels[option]}
                        </ToggleButton>
                      ))}
                    </ToggleButtonGroup>
                  </Box>
                )}
                {shownTasks?.length === 0 ? (
                  <Box sx={{ p: 2 }}>
                    <Alert severity="info">
                      {taskFilter === 'review'
                        ? messages.tasks.noneForReview
                        : messages.tasks.noneMine}
                    </Alert>
                  </Box>
                ) : (
                  <List>
                    {shownTasks?.map((task) => (
                      <ListItem
                        key={task.id}
                        // Pressing a task shows what it says.
                        disableGutters
                        sx={{ gap: 1.5, pr: 2, pl: 0 }}
                      >
                        <ListItemButton
                          onClick={() => setViewingTask(task)}
                          sx={{ flex: '1 1 auto', minWidth: 0, pr: 0 }}
                        >
                          <ListItemText
                            primary={task.title}
                            secondary={
                              <>
                                {task.assignee
                                  ? `${messages.tasks.assignee}: ${nameWithUsername(task.assignee)}`
                                  : messages.tasks.noAssignee}
                                {task.due_date &&
                                  ` · ${messages.tasks.dueDate}: ${formatDate(task.due_date)}`}
                                {/* A deadline that has passed is a fact, not a status; it is said in red. */}
                                {task.is_overdue && (
                                  <Typography component="span" color="error">
                                    {` · ${messages.tasks.pastDue}`}
                                  </Typography>
                                )}
                              </>
                            }
                          />
                        </ListItemButton>
                        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                          <TaskReviewChip task={task} />
                          <StatusChip status={task.status} />
                        </Stack>
                      </ListItem>
                    ))}
                  </List>
                )}
              </>
            )}
          </Card>
        </Box>
      )}

      {/* Everybody who sees the project reads the budget; its own lead says what
          is planned, and whoever works in the project adds the lines. */}
      {project && budget && (
        <BudgetCard
          project={project}
          budget={budget}
          canManage={ownsProject}
          // Whoever is in the project and does not only watch may change the lines.
          canEdit={project.role !== null && project.role !== 'viewer'}
          onPlannedChange={() => setChangingBudget(true)}
          onAdd={() => setAddingItem(true)}
          onChange={setEditingItem}
          onDelete={setDeletingItem}
        />
      )}

      {/* Everybody who sees the project reads its stages; only its own lead makes them. */}
      {project && checkpoints && (
        <CheckpointsCard
          checkpoints={checkpoints}
          canManage={ownsProject}
          onCreate={() => setCreatingCheckpoint(true)}
          onChange={setEditingCheckpoint}
          onDelete={setDeletingCheckpoint}
          onOpenTask={openTask}
        />
      )}

      {/* Everybody who sees the project may download its documents; whoever
          works in it adds them and gives them newer versions, and the uploader
          or its own lead takes them away. */}
      {project && documents && (
        <DocumentsCard
          documents={documents}
          canAdd={project.role !== null && project.role !== 'viewer'}
          canDelete={(document) =>
            project.role === 'owner' || document.uploaded_by?.id === user?.id
          }
          onAdd={() => setUploadingDocument(true)}
          onNewVersion={setVersioningDocument}
          onShowVersions={setVersionsDocument}
          onDelete={setDeletingDocument}
        />
      )}

      {/* The overview of the reports is for leads: the project's own and one looking in. */}
      {user?.is_project_lead && reportsError && (
        <Alert
          severity="error"
          action={
            <Button color="inherit" size="small" onClick={reloadReports}>
              {messages.common.retry}
            </Button>
          }
        >
          {reportsError}
        </Alert>
      )}
      {project && tasks && reports && user?.is_project_lead && (
        <ProjectReports reports={reports} onOpenTask={openTask} />
      )}

      {/* The history is for everybody who sees the project, and it is only read. */}
      {project && actions && <ProjectHistory actions={actions} />}

      <MemberAddDialog
        open={addingMember}
        projectId={id}
        members={members ?? []}
        onClose={() => setAddingMember(false)}
        onAdded={reloadAll}
      />
      {removing && (
        <MemberRemoveDialog
          member={removing}
          onClose={() => setRemoving(null)}
          onRemoved={reloadAll}
        />
      )}
      {viewing && (
        <MemberDetailsDialog
          member={viewing}
          tasks={tasks ?? []}
          onClose={() => setViewing(null)}
          onSaved={reloadAll}
        />
      )}
      <TaskCreateDialog
        open={creatingTask}
        projectId={id}
        members={members ?? []}
        onClose={() => setCreatingTask(false)}
        onCreated={reloadAll}
      />
      {taskShown &&
        // The lead corrects everything and may delete; the others only read
        // or, as the assignee, say how far the task is.
        (ownsProject ? (
          <TaskEditDialog
            task={taskShown}
            members={members ?? []}
            onClose={closeTask}
            onSaved={taskSaved}
            onDeleted={reloadAll}
          />
        ) : (
          <TaskDetailsDialog
            task={taskShown}
            // Whoever does the task says how far it is, unless they only watch.
            canSetStatus={
              project?.role !== 'viewer' && taskShown.assignee?.id === user?.id
            }
            // Whoever is in the project and does not only watch may comment.
            canComment={project?.role !== null && project?.role !== 'viewer'}
            onClose={closeTask}
            onSaved={taskSaved}
          />
        ))}
      {(creatingCheckpoint || editingCheckpoint) && (
        <CheckpointDialog
          projectId={id}
          checkpoint={editingCheckpoint}
          members={members ?? []}
          tasks={tasks ?? []}
          onClose={() => {
            setCreatingCheckpoint(false)
            setEditingCheckpoint(null)
          }}
          onSaved={reloadAll}
        />
      )}
      {deletingCheckpoint && (
        <CheckpointDeleteDialog
          checkpoint={deletingCheckpoint}
          onClose={() => setDeletingCheckpoint(null)}
          onDeleted={() => {
            setDeletingCheckpoint(null)
            reload()
          }}
        />
      )}
      {editing && project && (
        <ProjectEditDialog
          project={project}
          onClose={() => setEditing(false)}
          onSaved={reloadAll}
        />
      )}
      {changingBudget && project && (
        <ProjectBudgetDialog
          project={project}
          onClose={() => setChangingBudget(false)}
          onSaved={reloadAll}
        />
      )}
      {(addingItem || editingItem) && (
        <BudgetItemDialog
          projectId={id}
          item={editingItem}
          onClose={() => {
            setAddingItem(false)
            setEditingItem(null)
          }}
          onSaved={reloadAll}
        />
      )}
      {deletingItem && (
        <BudgetItemDeleteDialog
          item={deletingItem}
          onClose={() => setDeletingItem(null)}
          onDeleted={() => {
            setDeletingItem(null)
            reloadAll()
          }}
        />
      )}
      {uploadingDocument && (
        <DocumentUploadDialog
          projectId={id}
          onClose={() => setUploadingDocument(false)}
          onUploaded={reload}
        />
      )}
      {versioningDocument && (
        <DocumentVersionDialog
          document={versioningDocument}
          onClose={() => setVersioningDocument(null)}
          onUploaded={reload}
        />
      )}
      {versionsDocument && (
        <DocumentVersionsDialog
          document={versionsDocument}
          onClose={() => setVersionsDocument(null)}
        />
      )}
      {deletingDocument && (
        <DocumentDeleteDialog
          document={deletingDocument}
          onClose={() => setDeletingDocument(null)}
          onDeleted={() => {
            setDeletingDocument(null)
            reload()
          }}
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
