// Mirrors the schemas in core/schemas.py on the Django side.
export type Role = 'owner' | 'admin' | 'member' | 'viewer'
export type TaskStatus = 'todo' | 'in_progress' | 'done'

export interface User {
  id: number
  username: string
  email: string
  first_name: string
  last_name: string
  is_project_lead: boolean
}

// A user as offered for adding to a project; outside one, only the name is public.
export interface UserOption {
  id: number
  username: string
}

export interface Project {
  id: number
  name: string
  description: string
  // Every project has a deadline.
  due_date: string
  created_at: string
}

// A project as one user sees it.
export interface ProjectWithRole extends Project {
  // The user's role in the project; null when they may only look into it.
  role: Role | null
  // The project's lead.
  lead: UserOption | null
}

export interface Membership {
  id: number
  user: User
  project_id: number
  role: Role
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
}

export interface ProjectInput {
  name: string
  description: string
  due_date: string
}

export interface MembershipInput {
  user_id: number
  role: Role
}

export interface TaskInput {
  title: string
  description: string
  assignee_id: number | null
  status: TaskStatus
  due_date: string | null
}
