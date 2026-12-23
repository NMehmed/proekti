// Mirrors the schemas in core/schemas.py on the Django side.
export type Role = 'owner' | 'admin' | 'member' | 'viewer'
export type TaskStatus = 'todo' | 'in_progress' | 'done'
export type ProjectStatus = 'active' | 'paused' | 'finished'

export interface User {
  id: number
  username: string
  email: string
  first_name: string
  last_name: string
  // What the user does, as they wrote it.
  position: string
  is_project_lead: boolean
}

// The personal information a user fills in; the username is not part of it.
export interface UserProfileInput {
  first_name: string
  last_name: string
  email: string
  position: string
}

// A user as offered for adding to a project; outside one, only the name is public.
export interface UserOption {
  id: number
  username: string
}

// Who leads a project, as everybody who sees the project may know them; no email.
export interface ProjectLead {
  id: number
  username: string
  first_name: string
  last_name: string
}

export interface Project {
  id: number
  name: string
  description: string
  // Every project has a deadline.
  due_date: string
  status: ProjectStatus
  // The deadline has passed and the project is not finished.
  is_overdue: boolean
  // What the lead foresees to spend, in euro with both places of the cents;
  // null until the lead sets it.
  planned_budget: string | null
  created_at: string
}

// A project as one user sees it.
export interface ProjectWithRole extends Project {
  // The user's role in the project; null when they may only look into it.
  role: Role | null
  // The project's lead.
  lead: ProjectLead | null
  // The share of the project's tasks that are finished, in whole percent.
  progress: number
  // When something last happened in the project.
  last_activity_at: string
}

export type MemberStatus = 'active' | 'inactive'

export interface Membership {
  id: number
  user: User
  project_id: number
  role: Role
  // What the lead wrote about the participant's responsibilities.
  responsibilities: string
  // Chosen by the participant themself, so that the others see it.
  status: MemberStatus
}

// A participant with what they do in the project: a row of the members list.
export interface MemberDetails extends Membership {
  task_count: number
  done_tasks: number
  // The share of their tasks that are finished, in whole percent.
  progress: number
  last_activity_at: string
}

export interface Task {
  id: number
  project_id: number
  title: string
  description: string
  status: TaskStatus
  due_date: string | null
  assignee: User | null
  created_at: string
  updated_at: string
  // Set once the assignee has sent the finished task to the lead for review.
  review_requested_at: string | null
  // What the lead last decided about a sent task; '' before any decision.
  review_decision: '' | 'approved' | 'returned'
  review_decided_at: string | null
  // What the assignee wrote about how the task was done; '' until they do.
  report: string
  // When the report was written; null while there is no report.
  report_at: string | null
  // Who wrote it, so that a report stays theirs when the task changes hands;
  // null while there is no report.
  report_by: User | null
  // Said of a task that is not done: whether its deadline is near, and whether
  // it has passed. A finished task is not reminded of.
  is_due_soon: boolean
  is_overdue: boolean
}

// A task of the signed-in user that waits, as the top bar lists it: not done,
// and its deadline near or passed. It comes with its project.
export interface WaitingTask extends Task {
  project_name: string
  // Whole days since the deadline passed; 0 while it has not.
  days_overdue: number
}

// A document of a project, as the list shows it: its newest version. Older
// versions are asked for by themselves.
export interface ProjectDocument {
  id: number
  project_id: number
  // The name it is listed and downloaded under.
  name: string
  // Its size in bytes.
  size: number
  // Whoever uploaded it; null once that account is gone.
  uploaded_by: User | null
  created_at: string
  // Which version of the document this is, from 1.
  version: number
}

// One version of a document, as the list of its versions names it.
export interface DocumentVersion {
  id: number
  // Which version of the document this is, from 1.
  version: number
  // Its size in bytes.
  size: number
  // Whoever uploaded it; null once that account is gone.
  uploaded_by: User | null
  created_at: string
  // What whoever uploaded it says changed; '' for the first version.
  note: string
}

// The report a participant wrote most recently, on the task it belongs to.
export interface LatestReport {
  task_id: number
  title: string
  status: TaskStatus
  // Whether that task waits for the lead, and what the lead decided about it.
  review_requested_at: string | null
  review_decision: '' | 'approved' | 'returned'
  report: string
  report_at: string
}

// A finished task that waits for the lead to look at it.
export interface WaitingReport {
  task_id: number
  title: string
  assignee: User | null
  report: string
  review_requested_at: string
}

// A participant of the project on the lead's overview of reports.
export interface ParticipantReports {
  id: number
  user: User
  role: Role
  // How many tasks they have in the project, and how many of them carry a report.
  task_count: number
  reported_tasks: number
  // Null when nothing they were assigned carries a report.
  latest_report: LatestReport | null
}

// The lead's overview of the reports in a project.
export interface Reports {
  waiting: WaitingReport[]
  participants: ParticipantReports[]
}

// Said by the lead alone; a deadline that passes does not change it.
export type CheckpointStatus = 'unfinished' | 'finished' | 'overdue'

// A task on a checkpoint, as far as the checkpoint shows it.
export interface CheckpointTask {
  id: number
  title: string
  status: TaskStatus
}

// A stage of a project: what it is to produce, who answers for it, by when,
// and the tasks that belong to it.
export interface Checkpoint {
  id: number
  project_id: number
  title: string
  expected_result: string
  responsible: User | null
  due_date: string | null
  status: CheckpointStatus
  tasks: CheckpointTask[]
  done_tasks: number
  // The share of its tasks that are finished, in whole percent.
  progress: number
  // Whether the deadline has passed; it says nothing about the status, which is
  // the lead's word alone.
  is_past_due: boolean
}

// What the lead says about a checkpoint when making or changing it.
export interface CheckpointInput {
  title: string
  expected_result: string
  responsible_id: number | null
  due_date: string | null
  status: CheckpointStatus
  task_ids: number[]
}

// What somebody did in a project, as the history names it.
export type ActionVerb =
  | 'project_created'
  | 'project_edited'
  | 'member_added'
  | 'member_edited'
  | 'member_removed'
  | 'task_created'
  | 'task_edited'
  | 'task_reported'
  | 'task_report_cleared'
  | 'task_sent_for_review'
  | 'task_approved'
  | 'task_returned'
  | 'task_commented'
  | 'task_deleted'
  | 'checkpoint_created'
  | 'checkpoint_edited'
  | 'checkpoint_deleted'
  | 'budget_item_added'
  | 'budget_item_edited'
  | 'budget_item_deleted'
  | 'document_uploaded'
  | 'document_new_version'
  | 'document_deleted'

// What one field of a thing was before and after; null when it was empty.
export interface ActionChange {
  field: string
  old: string | null
  new: string | null
}

// One line of a project's history.
export interface Action {
  id: number
  project_id: number
  // Null for an account that has since been deleted.
  actor: User | null
  verb: ActionVerb
  // The name of what it was done to, as it was then.
  target_title: string
  changes: ActionChange[]
  created_at: string
}

export interface TaskDecisionInput {
  decision: 'approved' | 'returned'
  // What has to be corrected; a return cannot go without it.
  comment?: string
}

export interface TaskComment {
  id: number
  task_id: number
  // Null for an account that has since been deleted.
  author: User | null
  text: string
  created_at: string
}

export interface ProjectInput {
  name: string
  description: string
  due_date: string
}

export interface ProjectStatusInput {
  status: ProjectStatus
}

// What the lead says about the planned budget; null takes the budget away.
export interface ProjectBudgetInput {
  planned_budget: string | null
}

// One line of a project's budget: what went, or goes, into one thing.
export interface BudgetItem {
  id: number
  project_id: number
  name: string
  // A sum in euro, said with both places of the cents.
  amount: string
  // Whoever changed it last, the making included; null for an account that has
  // since been deleted.
  updated_by: User | null
  created_at: string
  updated_at: string
}

// What is said about a line of the budget when it is made or changed.
export interface BudgetItemInput {
  name: string
  amount: string
}

// The budget of a project: its lines, what they come to, and what is left of
// what was planned.
export interface Budget {
  items: BudgetItem[]
  total: string
  planned_budget: string | null
  // Below zero once more was spent than planned; null while nothing is planned.
  remaining: string | null
}

// The details of a project, as its lead changes them.
export interface ProjectDetailsInput {
  name: string
  description: string
  due_date: string
}

export interface MembershipInput {
  user_id: number
  role: Role
}

// Each field has one author: the status is the participant's own say, the
// responsibilities are the lead's.
export interface MemberUpdateInput {
  status?: MemberStatus
  responsibilities?: string
}

export interface TaskInput {
  title: string
  description: string
  assignee_id: number | null
  status: TaskStatus
  due_date: string | null
}

// What may change on a task; a field that is left out stays as it is.
export interface TaskUpdateInput {
  title?: string
  description?: string
  assignee_id?: number | null
  status?: TaskStatus
  due_date?: string | null
  // The assignee's account of how the task was done.
  report?: string
}
