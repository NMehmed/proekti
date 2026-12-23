import { download, request, upload } from './client'
import type {
  Budget,
  BudgetItem,
  BudgetItemInput,
  DocumentVersion,
  MemberDetails,
  MemberUpdateInput,
  Membership,
  MembershipInput,
  UserProfileInput,
  ProjectBudgetInput,
  ProjectDocument,
  ProjectDetailsInput,
  ProjectStatusInput,
  ProjectWithRole,
  ProjectInput,
  Action,
  Checkpoint,
  CheckpointInput,
  Reports,
  Task,
  TaskComment,
  TaskDecisionInput,
  TaskInput,
  TaskUpdateInput,
  User,
  UserOption,
  WaitingTask,
} from './types'

export const getCsrfToken = () =>
  request<{ csrf_token: string }>('GET', '/api/auth/csrf')

export const register = (payload: {
  username: string
  email: string
  password: string
}) => request<User>('POST', '/api/auth/register', payload)

export const login = (payload: { username: string; password: string }) =>
  request<User>('POST', '/api/auth/login', payload)

export const logout = () => request<void>('POST', '/api/auth/logout')

export const me = () => request<User>('GET', '/api/auth/me')

// Fills in the profile; the username cannot be changed.
export const updateMe = (payload: UserProfileInput) =>
  request<User>('PATCH', '/api/auth/me', payload)

export const listUsers = () => request<UserOption[]>('GET', '/api/users')

export const listProjects = () =>
  request<ProjectWithRole[]>('GET', '/api/projects')

export const createProject = (payload: ProjectInput) =>
  request<ProjectWithRole>('POST', '/api/projects', payload)

export const getProject = (projectId: number) =>
  request<ProjectWithRole>('GET', `/api/projects/${projectId}`)

export const updateProjectStatus = (
  projectId: number,
  payload: ProjectStatusInput,
) => request<ProjectWithRole>('PATCH', `/api/projects/${projectId}`, payload)

export const updateProject = (projectId: number, payload: ProjectDetailsInput) =>
  request<ProjectWithRole>('PATCH', `/api/projects/${projectId}`, payload)

// Says what is foreseen to be spent; a null budget takes it away.
export const updateProjectBudget = (
  projectId: number,
  payload: ProjectBudgetInput,
) => request<ProjectWithRole>('PATCH', `/api/projects/${projectId}`, payload)

// The lines of the budget, their sum and what is left of what was planned.
export const listBudget = (projectId: number) =>
  request<Budget>('GET', `/api/projects/${projectId}/budget`)

export const createBudgetItem = (projectId: number, payload: BudgetItemInput) =>
  request<BudgetItem>('POST', `/api/projects/${projectId}/budget/items`, payload)

export const updateBudgetItem = (
  projectId: number,
  itemId: number,
  payload: BudgetItemInput,
) =>
  request<BudgetItem>(
    'PATCH',
    `/api/projects/${projectId}/budget/items/${itemId}`,
    payload,
  )

export const deleteBudgetItem = (projectId: number, itemId: number) =>
  request<void>('DELETE', `/api/projects/${projectId}/budget/items/${itemId}`)

export const deleteProject = (projectId: number) =>
  request<void>('DELETE', `/api/projects/${projectId}`)

export const listMembers = (projectId: number) =>
  request<MemberDetails[]>('GET', `/api/projects/${projectId}/members`)

export const updateMember = (
  projectId: number,
  memberId: number,
  payload: MemberUpdateInput,
) =>
  request<MemberDetails>(
    'PATCH',
    `/api/projects/${projectId}/members/${memberId}`,
    payload,
  )

export const addMember = (projectId: number, payload: MembershipInput) =>
  request<Membership>('POST', `/api/projects/${projectId}/members`, payload)

export const removeMember = (projectId: number, memberId: number) =>
  request<void>('DELETE', `/api/projects/${projectId}/members/${memberId}`)

export const listTasks = (projectId: number) =>
  request<Task[]>('GET', `/api/projects/${projectId}/tasks`)

export const createTask = (projectId: number, payload: TaskInput) =>
  request<Task>('POST', `/api/projects/${projectId}/tasks`, payload)

// Changes a task: its assignee may set the status, the lead anything.
export const updateTask = (
  projectId: number,
  taskId: number,
  payload: TaskUpdateInput,
) => request<Task>('PATCH', `/api/projects/${projectId}/tasks/${taskId}`, payload)

// Sends a finished task to the lead for review; for the person it is assigned to.
export const sendTaskForReview = (projectId: number, taskId: number) =>
  request<Task>('POST', `/api/projects/${projectId}/tasks/${taskId}/review`)

// The lead's answer to a task that waits for review; a return carries what to correct.
export const decideTaskReview = (
  projectId: number,
  taskId: number,
  payload: TaskDecisionInput,
) =>
  request<Task>(
    'POST',
    `/api/projects/${projectId}/tasks/${taskId}/review/decision`,
    payload,
  )

export const listTaskComments = (projectId: number, taskId: number) =>
  request<TaskComment[]>('GET', `/api/projects/${projectId}/tasks/${taskId}/comments`)

export const addTaskComment = (projectId: number, taskId: number, text: string) =>
  request<TaskComment>('POST', `/api/projects/${projectId}/tasks/${taskId}/comments`, {
    text,
  })

// The lead's overview of the reports in a project: what waits for them and
// what every participant reported last.
export const listReports = (projectId: number) =>
  request<Reports>('GET', `/api/projects/${projectId}/reports`)

// Deletes a task; for the lead of the project.
export const deleteTask = (projectId: number, taskId: number) =>
  request<void>('DELETE', `/api/projects/${projectId}/tasks/${taskId}`)

// The checkpoints of a project, by their deadlines; for everybody who sees the project.
export const listCheckpoints = (projectId: number) =>
  request<Checkpoint[]>('GET', `/api/projects/${projectId}/checkpoints`)

// Adds a checkpoint; for the lead of the project.
export const createCheckpoint = (projectId: number, payload: CheckpointInput) =>
  request<Checkpoint>('POST', `/api/projects/${projectId}/checkpoints`, payload)

// Changes a checkpoint; for the lead of the project.
export const updateCheckpoint = (
  projectId: number,
  checkpointId: number,
  payload: CheckpointInput,
) =>
  request<Checkpoint>(
    'PATCH',
    `/api/projects/${projectId}/checkpoints/${checkpointId}`,
    payload,
  )

// Deletes a checkpoint; its tasks stay in the project.
export const deleteCheckpoint = (projectId: number, checkpointId: number) =>
  request<void>('DELETE', `/api/projects/${projectId}/checkpoints/${checkpointId}`)

// What was done in a project, newest first; for everybody who sees the project.
export const listHistory = (projectId: number) =>
  request<Action[]>('GET', `/api/projects/${projectId}/history`)

// The signed-in user's tasks that wait, in every project: not done, and the
// deadline near or passed. The top bar counts them.
export const listWaitingTasks = () => request<WaitingTask[]>('GET', '/api/tasks')

// Said by a page after tasks changed, so that the top bar counts them anew.
export const TASKS_CHANGED_EVENT = 'proekti:tasks-changed'

export const tasksChanged = () =>
  window.dispatchEvent(new Event(TASKS_CHANGED_EVENT))

// The files kept for a project, newest first, for everybody who sees it.
export const listDocuments = (projectId: number) =>
  request<ProjectDocument[]>('GET', `/api/projects/${projectId}/documents`)

// The most a document may weigh, as on the server (DOCUMENT_MAX_BYTES).
export const DOCUMENT_MAX_BYTES = 20 * 1024 * 1024

// Adds a file to the project; whoever works in the project may.
export const uploadDocument = (projectId: number, form: FormData) =>
  upload<ProjectDocument>(`/api/projects/${projectId}/documents`, form)

export const deleteDocument = (projectId: number, documentId: number) =>
  request<void>('DELETE', `/api/projects/${projectId}/documents/${documentId}`)

// Has the browser offer to save a document under its name; a version of a
// document is saved the same way.
export const downloadDocument = (projectId: number, documentId: number, name: string) =>
  download(`/api/projects/${projectId}/documents/${documentId}/download`, name)

// Every version of a document, newest first, for everybody who sees the project.
export const listDocumentVersions = (projectId: number, documentId: number) =>
  request<DocumentVersion[]>(
    'GET',
    `/api/projects/${projectId}/documents/${documentId}/versions`,
  )

// The most letters a version's note may have, as on the server (DOCUMENT_NOTE_MAX).
export const DOCUMENT_NOTE_MAX = 500

// Adds a newer version of a document; whoever works in the project may.
export const addDocumentVersion = (
  projectId: number,
  documentId: number,
  form: FormData,
) =>
  upload<ProjectDocument>(
    `/api/projects/${projectId}/documents/${documentId}/versions`,
    form,
  )
